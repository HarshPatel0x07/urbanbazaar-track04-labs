"""D02 edition-based redefinition: old and new code see their own column name over the same rows."""
import os

import oracledb

DSN = "127.0.0.1:1521/FREEPDB1"
CHILD = "D02_V2"


def connect(edition=None):
    con = oracledb.connect(user=os.environ["APP_USER"], password=os.environ["APP_PASSWORD"], dsn=DSN)
    if edition:
        con.cursor().execute(f"ALTER SESSION SET EDITION = {edition}")
    return con


def run(tag, cur, sql, shown=None):
    print(f"{tag}> {shown or sql}")
    try:
        cur.execute(sql)
    except oracledb.Error as exc:
        print("    " + exc.args[0].message.split("\n")[0])
        return
    if cur.description:
        print("    " + " | ".join(d[0].lower() for d in cur.description))
        for row in cur.fetchall():
            print("    " + " | ".join("" if v is None else str(v) for v in row))
    elif sql.split()[0].upper() in ("INSERT", "UPDATE"):
        print(f"    {cur.rowcount} row(s)")
    else:
        print("    done")


def section(name):
    print(f"### BEGIN {name}")


old, new = connect(), connect(CHILD)
o, n = old.cursor(), new.cursor()

section("ebr_base")
run("old", o, "SELECT SYS_CONTEXT('USERENV', 'CURRENT_EDITION_NAME') AS edition FROM dual")
run("old", o, "CREATE TABLE t04_sales_tab (order_id NUMBER, line_no NUMBER, net_sales NUMBER(12,2), "
              "PRIMARY KEY (order_id, line_no))")
run("old", o, "INSERT INTO t04_sales_tab VALUES (250000, 1, 88.00)")
run("old", o, "INSERT INTO t04_sales_tab VALUES (250000, 2, 131.00)")
run("old", o, "COMMIT")
run("old", o, "CREATE OR REPLACE EDITIONING VIEW t04_sales AS "
              "SELECT order_id, line_no, net_sales FROM t04_sales_tab")
print("### END ebr_base")

section("ebr_child")
run("old", o, "ALTER TABLE t04_sales_tab ADD (net_revenue NUMBER(12,2))")
run("new", n, "SELECT SYS_CONTEXT('USERENV', 'CURRENT_EDITION_NAME') AS edition FROM dual")
run("new", n, "CREATE OR REPLACE EDITIONING VIEW t04_sales AS "
              "SELECT order_id, line_no, net_revenue FROM t04_sales_tab")
run("new", n, "CREATE OR REPLACE TRIGGER t04_sales_forward BEFORE INSERT OR UPDATE ON t04_sales_tab "
              "FOR EACH ROW FORWARD CROSSEDITION BEGIN :NEW.net_revenue := :NEW.net_sales; END;")
run("new", n, "CREATE OR REPLACE TRIGGER t04_sales_reverse BEFORE INSERT OR UPDATE ON t04_sales_tab "
              "FOR EACH ROW REVERSE CROSSEDITION BEGIN :NEW.net_sales := :NEW.net_revenue; END;")
print("new> -- apply the forward trigger to the rows that already exist")
n.execute("""
DECLARE
  c INTEGER := DBMS_SQL.OPEN_CURSOR;
  done INTEGER;
BEGIN
  DBMS_SQL.PARSE(c => c, statement => 'UPDATE t04_sales_tab SET net_sales = net_sales',
    language_flag => DBMS_SQL.NATIVE, apply_crossedition_trigger => 't04_sales_forward');
  done := DBMS_SQL.EXECUTE(c);
  DBMS_SQL.CLOSE_CURSOR(c);
  COMMIT;
END;""")
print("    done")
run("old", o, "SELECT line_no, net_sales FROM t04_sales ORDER BY line_no")
run("new", n, "SELECT line_no, net_revenue FROM t04_sales ORDER BY line_no")
print("### END ebr_child")

section("ebr_both_write")
run("old", o, "INSERT INTO t04_sales (order_id, line_no, net_sales) VALUES (250000, 3, 1070.40)")
run("old", o, "COMMIT")
run("new", n, "UPDATE t04_sales SET net_revenue = 132.00 WHERE order_id = 250000 AND line_no = 2")
run("new", n, "COMMIT")
run("old", o, "SELECT line_no, net_sales FROM t04_sales ORDER BY line_no")
run("new", n, "SELECT line_no, net_revenue FROM t04_sales ORDER BY line_no")
run("old", o, "SELECT SUM(net_revenue) FROM t04_sales")
run("new", n, "SELECT SUM(net_sales) FROM t04_sales")
print("### END ebr_both_write")

section("ebr_objects")
run("old", o, "SELECT object_name, object_type, edition_name, status FROM user_objects_ae "
              "WHERE object_name LIKE 'T04\\_SALES%' ESCAPE '\\' AND object_type IN ('VIEW', 'TRIGGER') "
              "ORDER BY object_name, edition_name",
    shown="SELECT object_name, object_type, edition_name, status FROM user_objects_ae ...")
run("new", n, "ALTER SESSION SET EDITION = ORA$BASE")
run("new", n, "SELECT SUM(net_sales) FROM t04_sales", shown="SELECT SUM(net_sales) FROM t04_sales  -- routed back")
print("### END ebr_objects")
old.close()
new.close()
