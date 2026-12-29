"""R03: rotate the nightly load's database password while 25 loads run, one user and then two."""
import oracledb

from oracle_common import admin_connection, connect, create_user, new_password, passwords, run, short


def setup(admin):
    for user in ("UB_OWNER", "UB_LOAD_A", "UB_LOAD_B", "UB_LOAD_R"):
        create_user(admin, user)
    run(admin, "ALTER USER ub_owner QUOTA UNLIMITED ON users")
    run(admin, "CREATE TABLE ub_owner.load_log (drill VARCHAR2(10), load_no NUMBER, loaded_by VARCHAR2(30))")
    for user in ("UB_LOAD_A", "UB_LOAD_B", "UB_LOAD_R"):
        run(admin, f"GRANT INSERT ON ub_owner.load_log TO {user}")


def login(user, password):
    try:
        with connect(user, password):
            return "ok"
    except oracledb.Error as error:
        return short(error)


def load(drill, number, credential):
    """One load: sign in, write one row, sign out."""
    try:
        with connect(credential["user"], credential["password"]) as conn:
            run(conn, "INSERT INTO ub_owner.load_log VALUES (:d, :n, USER)", d=drill, n=number)
            conn.commit()
        return "ok"
    except oracledb.Error as error:
        return short(error)


def set_password(admin, user, password):
    run(admin, f'ALTER USER {user} IDENTIFIED BY "{password}"')
    passwords[user] = password


def change_in_place(admin, store):
    set_password(admin, "UB_LOAD_A", new_password())
    print("rotate: new password for UB_LOAD_A, store now holds v2")
    return {"user": "UB_LOAD_A", "password": passwords["UB_LOAD_A"], "version": 2}


def switch_to_b(admin, store):
    set_password(admin, "UB_LOAD_B", new_password())
    with connect("UB_LOAD_B") as conn:
        run(conn, "INSERT INTO ub_owner.load_log VALUES ('smoke', 0, USER)")
        conn.rollback()
    print("rotate: UB_LOAD_B set and smoke-tested, store now holds UB_LOAD_B")
    return {"user": "UB_LOAD_B", "password": passwords["UB_LOAD_B"], "version": 2}


def drill(admin, name, rotate):
    """25 loads, with the rotation before load 13. Load 13 still holds the login it read earlier."""
    store = {"user": "UB_LOAD_A", "password": passwords["UB_LOAD_A"], "version": 1}
    stale = dict(store)
    results = []
    for number in range(1, 26):
        if number == 13:
            store = rotate(admin, store)
        used = stale if number == 13 else dict(store)
        results.append(load(name, number, used))
        if 12 <= number <= 14:
            print(f"load {number:>2}  {used['user']} v{used['version']}  {results[-1]}")
    ok = results.count("ok")
    print(f"25 loads: {ok} ok, {25 - ok} failed")
    return stale


def drain_and_retire(admin, stale):
    open_sessions = run(admin, "SELECT COUNT(*) FROM v$session WHERE username = 'UB_LOAD_A'")[0][0]
    print(f"open UB_LOAD_A sessions after load 25: {open_sessions}")
    run(admin, "ALTER USER ub_load_a ACCOUNT LOCK")
    print("retire: ALTER USER ub_load_a ACCOUNT LOCK")
    print(f"the stale login tries again: {login('UB_LOAD_A', stale['password'])}")


def retry_storm(admin):
    print("\n== One user: a worker with the old password retries ==")
    run(admin, "ALTER USER ub_load_a ACCOUNT UNLOCK")
    old = passwords["UB_LOAD_A"]
    set_password(admin, "UB_LOAD_A", new_password())
    default = run(admin, "SELECT limit FROM dba_profiles WHERE profile = 'DEFAULT' "
                         "AND resource_name = 'FAILED_LOGIN_ATTEMPTS'")[0][0]
    print(f"DEFAULT profile in this image: FAILED_LOGIN_ATTEMPTS {default}")
    limit = 10  # Oracle's documented default, set here because the image relaxed it
    run(admin, f"CREATE PROFILE ub_load_limits LIMIT FAILED_LOGIN_ATTEMPTS {limit} PASSWORD_LOCK_TIME 1")
    run(admin, "ALTER USER ub_load_a PROFILE ub_load_limits")
    print(f"UB_LOAD_A now uses ub_load_limits: FAILED_LOGIN_ATTEMPTS {limit}")
    for number in range(1, limit + 1):
        result = login("UB_LOAD_A", old)
        if number in (1, limit):
            print(f"old password, try {number:>2}: {result}")
    print(f"the load with the new password: {login('UB_LOAD_A', passwords['UB_LOAD_A'])}")
    run(admin, "ALTER USER ub_load_a ACCOUNT UNLOCK")


def ask(session):
    try:
        return f"the session still reads as {run(session, 'SELECT USER FROM dual')[0][0]}"
    except oracledb.Error as error:
        return short(error)


def open_sessions(admin):
    print("\n== A new password does not end an open session ==")
    session = connect("UB_LOAD_A")
    set_password(admin, "UB_LOAD_A", new_password())
    print(f"after a new password: {ask(session)}")
    run(admin, "ALTER USER ub_load_a ACCOUNT LOCK")
    print(f"after ACCOUNT LOCK:   {ask(session)}")
    for sid, serial in run(admin, "SELECT sid, serial# FROM v$session WHERE username = 'UB_LOAD_A'"):
        run(admin, f"ALTER SYSTEM KILL SESSION '{sid},{serial}' IMMEDIATE")
    print(f"after KILL SESSION:   {ask(session)}")
    try:
        session.close()
    except oracledb.Error:
        pass
    run(admin, "ALTER USER ub_load_a ACCOUNT UNLOCK")


def gradual_rollover(admin):
    print("\n== Gradual password rollover: one user, two passwords for a while ==")
    run(admin, "CREATE PROFILE ub_rollover LIMIT PASSWORD_ROLLOVER_TIME 1/24")
    run(admin, "ALTER USER ub_load_r PROFILE ub_rollover")
    old = passwords["UB_LOAD_R"]
    set_password(admin, "UB_LOAD_R", new_password())
    for moment in ("after the change", "after EXPIRE PASSWORD ROLLOVER PERIOD"):
        status = run(admin, "SELECT account_status FROM dba_users WHERE username = 'UB_LOAD_R'")[0][0]
        print(f"{moment}: {status}")
        print(f"  old password: {login('UB_LOAD_R', old)}")
        print(f"  new password: {login('UB_LOAD_R', passwords['UB_LOAD_R'])}")
        if moment == "after the change":
            run(admin, "ALTER USER ub_load_r EXPIRE PASSWORD ROLLOVER PERIOD")


def main():
    admin = admin_connection()
    print(run(admin, "SELECT banner_full FROM v$version")[0][0].splitlines()[0])
    setup(admin)
    print("\n== One user: change UB_LOAD_A's password while loads run ==")
    drill(admin, "single", change_in_place)
    print("\n== Two users: prepare UB_LOAD_B, switch, drain, then retire UB_LOAD_A ==")
    stale = drill(admin, "two", switch_to_b)
    drain_and_retire(admin, stale)
    retry_storm(admin)
    open_sessions(admin)
    gradual_rollover(admin)


if __name__ == "__main__":
    main()
