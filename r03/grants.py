"""R03: find the least privilege the nightly MERGE needs, then audit the grants against a policy."""
import threading

import oracledb

from oracle_common import admin_connection, attempt, connect, create_user, run, short

TABLE = "ub_owner.partner_lines"
OBJECT = "UB_OWNER.PARTNER_LINES"
MERGE = """MERGE INTO ub_owner.partner_lines t
USING (SELECT 250000 order_id, 1 line_no, 88.00 gross, 4.19 gst FROM dual UNION ALL
       SELECT 250000, 2, 131.00, 6.24 FROM dual UNION ALL
       SELECT 250000, 3, 1070.40, 50.97 FROM dual) s
ON (t.order_id = s.order_id AND t.line_no = s.line_no)
WHEN MATCHED THEN UPDATE SET t.gross = s.gross, t.gst = s.gst
WHEN NOT MATCHED THEN INSERT (order_id, line_no, gross, gst)
     VALUES (s.order_id, s.line_no, s.gross, s.gst)"""


def setup(admin):
    for user in ("UB_OWNER", "UB_LOAD_A", "UB_LOAD_B", "UB_REPORT", "UB_AUDITOR"):
        create_user(admin, user)
    run(admin, "ALTER USER ub_owner QUOTA UNLIMITED ON users")
    run(admin, f"CREATE TABLE {TABLE} (order_id NUMBER, line_no NUMBER, gross NUMBER(12,2), "
               "gst NUMBER(12,2), PRIMARY KEY (order_id, line_no))")
    run(admin, "GRANT SELECT_CATALOG_ROLE TO ub_auditor")


def merge_needs(admin):
    print("== What does the nightly MERGE need? UB_LOAD_A runs it ==")
    run(admin, f"GRANT INSERT, UPDATE ON {TABLE} TO ub_load_a")
    with connect("UB_LOAD_A") as load:
        first = attempt("INSERT, UPDATE: load order 250000", load, MERGE)
        second = attempt("INSERT, UPDATE: load it again", load, MERGE)
    if first and second:
        return None
    for privilege in ("READ", "SELECT"):
        run(admin, f"GRANT {privilege} ON {TABLE} TO ub_load_a")
        with connect("UB_LOAD_A") as load:
            if attempt(f"plus {privilege}: load it again", load, MERGE):
                return privilege
        run(admin, f"REVOKE {privilege} ON {TABLE} FROM ub_load_a")
    raise SystemExit("the MERGE still fails")


def waiting_load(report):
    """Start the load while the reader holds its lock, look after 3 seconds, then release the lock."""
    with connect("UB_LOAD_A") as load:
        worker = threading.Thread(target=attempt, args=("  the load, after the reader let go", load, MERGE))
        worker.start()
        worker.join(timeout=3)
        print(f"{'  the load, 3 seconds later':<44} {'still waiting' if worker.is_alive() else 'done'}")
        report.rollback()
        worker.join()


def report_reader(admin):
    print("\n== A report reader: SELECT or READ? ==")
    run(admin, f"GRANT SELECT ON {TABLE} TO ub_report")
    with connect("UB_REPORT") as report:
        attempt("SELECT: count the lines", report, f"SELECT COUNT(*) FROM {TABLE}")
        try:
            run(report, f"LOCK TABLE {TABLE} IN EXCLUSIVE MODE")
            print(f"{'SELECT: lock the whole table':<44} ok")
        except oracledb.Error as error:
            print(f"{'SELECT: lock the whole table':<44} {short(error)}")
        waiting_load(report)
    run(admin, f"REVOKE SELECT ON {TABLE} FROM ub_report")
    run(admin, f"GRANT READ ON {TABLE} TO ub_report")
    with connect("UB_REPORT") as report:
        attempt("READ: count the lines", report, f"SELECT COUNT(*) FROM {TABLE}")
        attempt("READ: lock the whole table", report, f"LOCK TABLE {TABLE} IN EXCLUSIVE MODE")


def observed(auditor, user):
    """Every grant the user can use: system, role, table, column and PUBLIC grants."""
    rows = {(p, "") for p, in run(auditor, "SELECT privilege FROM dba_sys_privs WHERE grantee = :u", u=user)}
    sources = [(user, "")]
    for role, in run(auditor, "SELECT granted_role FROM dba_role_privs WHERE grantee = :u", u=user):
        rows.add((f"ROLE {role}", ""))
        if run(auditor, "SELECT oracle_maintained FROM dba_roles WHERE role = :r", r=role)[0][0] == "N":
            sources.append((role, f" via {role}"))
    sources.append(("PUBLIC", " via PUBLIC"))
    for source, label in sources:
        rows |= {(p, o + label) for p, o in run(auditor, "SELECT privilege, owner || '.' || table_name "
                 "FROM dba_tab_privs WHERE grantee = :s AND owner = 'UB_OWNER'", s=source)}
        rows |= {(f"{p} ({c})", o + label) for p, c, o in run(auditor, "SELECT privilege, column_name, "
                 "owner || '.' || table_name FROM dba_col_privs WHERE grantee = :s AND owner = 'UB_OWNER'",
                 s=source)}
    return rows


def audit(auditor, policy):
    problems = 0
    for user, expected in policy.items():
        seen = observed(auditor, user)
        missing, extra = sorted(expected - seen), sorted(seen - expected)
        problems += len(missing) + len(extra)
        print(f"{user:<10} missing {len(missing)}, extra {len(extra)}")
        for kind, rows in (("missing", missing), ("extra", extra)):
            for privilege, obj in rows:
                print(f"  {kind:<8} {privilege}{' on ' + obj if obj else ''}")
    print("audit:", "PASS" if not problems else "FAIL")


def table_view(auditor, user):
    rows = run(auditor, "SELECT privilege FROM dba_tab_privs WHERE grantee = :u AND owner = 'UB_OWNER' "
                        "ORDER BY privilege", u=user)
    print(f"DBA_TAB_PRIVS alone says {user} has: {', '.join(r[0] for r in rows)}")


def drift(admin, load_read):
    if load_read:
        run(admin, f"GRANT {load_read} ON {TABLE} TO ub_load_b")
    run(admin, f"GRANT INSERT ON {TABLE} TO ub_load_b")
    run(admin, f"GRANT UPDATE (gst) ON {TABLE} TO ub_load_b")
    run(admin, "CREATE ROLE ub_hotfix")
    run(admin, f"GRANT DELETE ON {TABLE} TO ub_hotfix")
    run(admin, "GRANT ub_hotfix TO ub_load_b")


def direct_revoke(admin):
    print("\n== Revoking a direct grant reaches open sessions at once ==")
    with connect("UB_LOAD_A") as session:
        insert = f"INSERT INTO {TABLE} VALUES (250001, 1, 10, 1)"
        run(session, insert)
        session.rollback()
        print(f"{'open session: insert a line, then roll back':<44} ok")
        run(admin, f"REVOKE INSERT ON {TABLE} FROM ub_load_a")
        print(f"admin: REVOKE INSERT ON {TABLE} FROM ub_load_a")
        attempt("same session: insert it again", session, insert)
    run(admin, f"GRANT INSERT ON {TABLE} TO ub_load_a")


def dba_overnight(admin, auditor, policy):
    print("\n== Overnight, somebody granted the loader DBA ==")
    run(admin, "GRANT DBA TO ub_load_a")
    audit(auditor, {"UB_LOAD_A": policy["UB_LOAD_A"]})
    probe = "SELECT COUNT(*) FROM dba_users WHERE username = 'UB_OWNER'"
    with connect("UB_LOAD_A") as session:
        attempt("open session: read DBA_USERS", session, probe)
        run(admin, "REVOKE DBA FROM ub_load_a")
        print("admin: REVOKE DBA FROM ub_load_a")
        attempt("same session: read DBA_USERS again", session, probe)
        attempt("same session: is DBA still enabled?", session,
                "SELECT role FROM session_roles WHERE role = 'DBA'")
    with connect("UB_LOAD_A") as fresh:
        attempt("new session: read DBA_USERS", fresh, probe)


def main():
    admin = admin_connection()
    print(run(admin, "SELECT banner_full FROM v$version")[0][0].splitlines()[0])
    setup(admin)
    load_read = merge_needs(admin)
    report_reader(admin)

    load = {("CREATE SESSION", ""), ("INSERT", OBJECT), ("UPDATE", OBJECT)}
    if load_read:
        load.add((load_read, OBJECT))
    policy = {"UB_LOAD_A": load, "UB_LOAD_B": set(load), "UB_REPORT": {("CREATE SESSION", ""), ("READ", OBJECT)}}
    drift(admin, load_read)
    with connect("UB_AUDITOR") as auditor:
        print("\n== Audit the grants against the policy ==")
        table_view(auditor, "UB_LOAD_B")
        audit(auditor, policy)
        with connect("UB_LOAD_B") as b:
            attempt("UB_LOAD_B loads order 250000", b, MERGE)
        print("\n== A PUBLIC grant makes the load work and the policy still fail ==")
        run(admin, f"GRANT UPDATE ON {TABLE} TO PUBLIC")
        with connect("UB_LOAD_B") as b:
            attempt("UB_LOAD_B loads order 250000", b, MERGE)
        audit(auditor, {"UB_LOAD_B": policy["UB_LOAD_B"]})
        run(admin, f"REVOKE UPDATE ON {TABLE} FROM PUBLIC")
        direct_revoke(admin)
        dba_overnight(admin, auditor, policy)


if __name__ == "__main__":
    main()
