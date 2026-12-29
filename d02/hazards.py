"""D02 Oracle DDL probes: implicit commit, required columns, locks, lock queues and invalidation."""
import os
import threading
import time

import oracledb

DSN = "127.0.0.1:1521/FREEPDB1"


def connect():
    return oracledb.connect(user=os.environ["APP_USER"], password=os.environ["APP_PASSWORD"], dsn=DSN)


def code(exc):
    return exc.args[0].message.split("\n")[0]


def run(cur, sql, show=True):
    if show:
        print("SQL>", sql)
    try:
        cur.execute(sql)
    except oracledb.Error as exc:
        print("    " + code(exc))
        return None
    if cur.description:
        rows = cur.fetchall()
        head = [d[0].lower() for d in cur.description]
        print("    " + " | ".join(head))
        for row in rows:
            print("    " + " | ".join("" if v is None else str(v) for v in row))
        return rows
    if show and sql.split()[0].lower() in ("insert", "update", "delete"):
        print(f"    {cur.rowcount} row(s)")
    elif show:
        print("    done")
    return []


def section(name):
    print(f"### BEGIN {name}")


def end(name):
    print(f"### END {name}")


def fresh(cur, table, extra=""):
    try:
        cur.execute(f"DROP TABLE {table} PURGE")
    except oracledb.Error:
        pass
    cur.execute(f"CREATE TABLE {table} (order_id NUMBER, line_no NUMBER, net_sales NUMBER(12,2){extra})")
    cur.execute(f"INSERT INTO {table} (order_id, line_no, net_sales) VALUES (250000, 1, 88)")
    cur.execute(f"INSERT INTO {table} (order_id, line_no, net_sales) VALUES (250000, 2, 131)")
    cur.connection.commit()


with connect() as db:
    cur = db.cursor()
    section("banner")
    print(cur.execute("SELECT banner_full FROM v$version").fetchone()[0].replace("\n", " "))
    print("python-oracledb", oracledb.__version__, "thin" if oracledb.is_thin_mode() else "thick")
    end("banner")

    section("implicit_commit")
    run(cur, "CREATE TABLE t04_sales (order_id NUMBER, line_no NUMBER, net_sales NUMBER(12,2))")
    run(cur, "INSERT INTO t04_sales VALUES (250000, 1, 88.00)")
    run(cur, "ALTER TABLE t04_sales ADD (note VARCHAR2(20))")
    run(cur, "ROLLBACK")
    run(cur, "SELECT COUNT(*) AS lines_kept FROM t04_sales")
    end("implicit_commit")

    section("failed_ddl_commits")
    run(cur, "INSERT INTO t04_sales (order_id, line_no, net_sales) VALUES (250000, 2, 131.00)")
    run(cur, "ALTER TABLE t04_sales ADD (net_sales NUMBER)")
    run(cur, "ROLLBACK")
    run(cur, "SELECT COUNT(*) AS lines_kept FROM t04_sales")
    end("failed_ddl_commits")

    section("required_column")
    run(cur, "ALTER TABLE t04_sales ADD (net_revenue NUMBER(12,2) NOT NULL)")
    run(cur, "ALTER TABLE t04_sales ADD (net_revenue NUMBER(12,2))")
    run(cur, "ALTER TABLE t04_sales MODIFY (net_revenue NOT NULL)")
    run(cur, "SELECT COUNT(net_revenue) AS count_column, COUNT(*) AS count_rows FROM t04_sales "
             "WHERE net_revenue IS NULL")
    end("required_column")

    section("novalidate")
    run(cur, "ALTER TABLE t04_sales ADD CONSTRAINT t04_revenue_nn CHECK (net_revenue IS NOT NULL) "
             "ENABLE NOVALIDATE")
    run(cur, "INSERT INTO t04_sales (order_id, line_no, net_sales) VALUES (250000, 3, 1070.40)")
    run(cur, "ALTER TABLE t04_sales MODIFY CONSTRAINT t04_revenue_nn VALIDATE")
    run(cur, "UPDATE t04_sales SET net_revenue = net_sales WHERE net_revenue IS NULL")
    run(cur, "COMMIT")
    run(cur, "ALTER TABLE t04_sales MODIFY CONSTRAINT t04_revenue_nn VALIDATE")
    run(cur, "ALTER TABLE t04_sales MODIFY (net_revenue NOT NULL)")
    end("novalidate")

    section("locks")
    cases = [
        ("add a nullable column", "ALTER TABLE t04_lock ADD (memo VARCHAR2(20))"),
        ("add a column with a default", "ALTER TABLE t04_lock ADD (flag NUMBER DEFAULT 0 NOT NULL)"),
        ("widen a number", "ALTER TABLE t04_lock MODIFY (net_sales NUMBER(14,2))"),
        ("rename a column", "ALTER TABLE t04_lock RENAME COLUMN spare TO spare2"),
        ("drop a column", "ALTER TABLE t04_lock DROP COLUMN spare"),
        ("add a check, not validated", "ALTER TABLE t04_lock ADD CONSTRAINT t04_lock_ck "
                                       "CHECK (net_sales >= 0) ENABLE NOVALIDATE"),
        ("create an index", "CREATE INDEX t04_lock_ix ON t04_lock (net_sales)"),
        ("create an index online", "CREATE INDEX t04_lock_ix ON t04_lock (net_sales) ONLINE"),
    ]
    print("A second session has updated line 1 and not committed. DDL_LOCK_TIMEOUT = 1.")
    for label, ddl in cases:
        fresh(cur, "t04_lock", ", spare NUMBER")
        with connect() as writer:
            writer.cursor().execute("UPDATE t04_lock SET net_sales = net_sales WHERE line_no = 1")
            ddl_con = connect()
            ddl_con.call_timeout = 8000
            ddl_cur = ddl_con.cursor()
            ddl_cur.execute("ALTER SESSION SET ddl_lock_timeout = 1")
            started = time.time()
            try:
                ddl_cur.execute(ddl)
                result = "ran"
            except oracledb.Error as exc:
                result = code(exc)[:90]
            elapsed = time.time() - started
            print(f"{label:<28} {elapsed:4.1f} s  {result}")
            writer.rollback()
            try:
                ddl_con.close()
            except oracledb.Error:
                pass
    end("locks")

    section("lock_queue")
    fresh(cur, "t04_lock")
    writer = connect()
    writer.cursor().execute("UPDATE t04_lock SET net_sales = net_sales WHERE line_no = 1")
    print("0 s: session A updates line 1 and keeps the transaction open")
    start = time.time()
    notes = {}

    def ddl_job():
        with connect() as con:
            c = con.cursor()
            c.execute("ALTER SESSION SET ddl_lock_timeout = 30")
            try:
                c.execute("ALTER TABLE t04_lock MODIFY (net_sales NUMBER(14,2))")
                notes["B"] = f"{time.time() - start:.0f} s: session B's ALTER (timeout 30) finished"
            except oracledb.Error as exc:
                notes["B"] = f"{time.time() - start:.0f} s: session B failed: {code(exc)}"

    def second_writer():
        with connect() as con:
            con.call_timeout = 20000
            try:
                con.cursor().execute("UPDATE t04_lock SET net_sales = net_sales WHERE line_no = 2")
                con.commit()
                notes["C"] = f"{time.time() - start:.0f} s: session C's update of line 2 finished"
            except oracledb.Error as exc:
                notes["C"] = f"{time.time() - start:.0f} s: session C failed: {code(exc)}"

    b = threading.Thread(target=ddl_job)
    b.start()
    print("0 s: session B runs ALTER TABLE ... MODIFY with DDL_LOCK_TIMEOUT = 30")
    time.sleep(3)
    c = threading.Thread(target=second_writer)
    c.start()
    print(f"{time.time() - start:.0f} s: session C updates line 2, a different row")
    time.sleep(3)
    print(f"{time.time() - start:.0f} s: waiting sessions seen in v$session:")
    for sid, event, blocker in cur.execute(
            "SELECT sid, event, blocking_session FROM v$session WHERE username = :u "
            "AND state = 'WAITING' AND wait_class <> 'Idle' ORDER BY sid", u=os.environ["APP_USER"].upper()):
        print(f"       sid {sid}: {event}, blocked by sid {blocker}")
    time.sleep(2)
    reader = cur.execute("SELECT SUM(net_sales) FROM t04_lock").fetchone()[0]
    print(f"{time.time() - start:.0f} s: a reader still gets SUM = {reader}")
    writer.commit()
    print(f"{time.time() - start:.0f} s: session A commits")
    b.join()
    c.join()
    for key in ("B", "C"):
        print(notes.get(key, f"{key}: no result"))
    writer.close()
    end("lock_queue")

    section("invalidation")
    fresh(cur, "t04_inv")
    cur.execute("CREATE TABLE t04_channel (order_id NUMBER, channel VARCHAR2(10))")
    for sql in (
            "CREATE OR REPLACE PROCEDURE p_named IS total NUMBER; BEGIN "
            "SELECT SUM(net_sales) INTO total FROM t04_inv; END;",
            "CREATE OR REPLACE PROCEDURE p_rowtype IS r t04_inv%ROWTYPE; BEGIN "
            "SELECT * INTO r FROM t04_inv WHERE line_no = 1; END;",
            "CREATE OR REPLACE PROCEDURE p_positional IS BEGIN "
            "INSERT INTO t04_inv VALUES (250000, 3, 1070.40); END;",
            "CREATE OR REPLACE PROCEDURE p_join IS n NUMBER; BEGIN "
            "SELECT COUNT(*) INTO n FROM t04_inv JOIN t04_channel USING (order_id) WHERE net_sales > 0; END;",
            "CREATE OR REPLACE VIEW v_named AS SELECT order_id, net_sales FROM t04_inv",
            "CREATE OR REPLACE VIEW v_star AS SELECT * FROM t04_inv"):
        cur.execute(sql)
    status = ("SELECT object_name, object_type, status FROM user_objects WHERE object_name IN "
              "('P_NAMED', 'P_ROWTYPE', 'P_POSITIONAL', 'P_JOIN', 'V_NAMED', 'V_STAR') ORDER BY 2, 1")
    run(cur, status, show=False)
    run(cur, "ALTER TABLE t04_inv ADD (net_revenue NUMBER(12,2))")
    run(cur, status, show=False)
    for name, kind in (("p_join", "PROCEDURE"), ("p_positional", "PROCEDURE"), ("p_rowtype", "PROCEDURE"),
                       ("v_named", "VIEW"), ("v_star", "VIEW")):
        cur.execute(f"SELECT status FROM user_objects WHERE object_name = '{name.upper()}'")
        if cur.fetchone()[0] != "VALID":
            try:
                cur.execute(f"ALTER {kind} {name} COMPILE")
            except oracledb.Error as exc:
                print("   ", code(exc))
    print("After ALTER ... COMPILE:")
    run(cur, status, show=False)
    run(cur, "SELECT name, line, SUBSTR(text, 1, 60) AS error FROM user_errors ORDER BY name, sequence",
        show=False)
    run(cur, "ALTER TABLE t04_inv RENAME COLUMN net_sales TO amount")
    run(cur, status, show=False)
    try:
        cur.execute("ALTER PROCEDURE p_named COMPILE")
    except oracledb.Error as exc:
        print("   ", code(exc))
    run(cur, "SELECT name, line, SUBSTR(text, 1, 60) AS error FROM user_errors WHERE name = 'P_NAMED' "
             "ORDER BY sequence", show=False)
    end("invalidation")
