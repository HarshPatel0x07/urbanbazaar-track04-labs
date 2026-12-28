"""What survives a rollback on Oracle: DML alone, then DML followed by DDL."""
from engines import connect

con = connect("oracle")
cur = con.cursor()
cur.execute("CREATE TABLE scratch_rows (n NUMBER(6))")


def count():
    cur.execute("SELECT COUNT(*) FROM scratch_rows")
    return cur.fetchone()[0]


cur.execute("INSERT INTO scratch_rows VALUES (1)")
con.rollback()
print(f"INSERT, ROLLBACK               {count()} rows")
cur.execute("INSERT INTO scratch_rows VALUES (1)")
cur.execute("ALTER TABLE scratch_rows ADD (note VARCHAR2(10))")
con.rollback()
print(f"INSERT, ALTER TABLE, ROLLBACK  {count()} rows")
cur.execute("DROP TABLE scratch_rows PURGE")
