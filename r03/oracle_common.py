"""Small helpers for the R03 drills. Every password is made up for one run and never printed."""
import os
import secrets

import oracledb

DSN = "127.0.0.1:1521/FREEPDB1"
passwords = {}


def admin_connection():
    conn = oracledb.connect(user="ub_admin", password=os.environ["UB_ADMIN_PW"], dsn=DSN)
    conn.autocommit = True
    return conn


def connect(user, password=None):
    return oracledb.connect(user=user, password=password or passwords[user], dsn=DSN)


def new_password():
    return "P" + secrets.token_hex(12)


def create_user(admin, user):
    passwords[user] = new_password()
    run(admin, f'CREATE USER {user} IDENTIFIED BY "{passwords[user]}" DEFAULT TABLESPACE users')
    run(admin, f"GRANT CREATE SESSION TO {user}")


def short(error):
    return str(error).splitlines()[0].strip()


def run(conn, statement, **binds):
    with conn.cursor() as cursor:
        cursor.execute(statement, binds)
        return cursor.fetchall() if cursor.description else cursor.rowcount


def attempt(label, conn, statement):
    """Run one statement on that connection, keep its work and print what happened."""
    try:
        result = run(conn, statement)
        conn.commit()
    except oracledb.Error as error:
        print(f"{label:<44} {short(error)}")
        try:
            conn.rollback()
        except oracledb.Error:
            pass
        return False
    if isinstance(result, list):
        detail = f", returns {result[0][0]}"
    elif statement.split()[0].upper() in ("INSERT", "UPDATE", "DELETE", "MERGE"):
        detail = f", {result} rows"
    else:
        detail = ""
    print(f"{label:<44} ok{detail}")
    return True
