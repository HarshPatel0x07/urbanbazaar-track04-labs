"""Drop only tables this test system can prove it created, whose run has stopped."""
from engines import connect

con = connect("oracle")
cur = con.cursor()
cur.execute("CREATE TABLE test_objects (name VARCHAR2(60), run_id VARCHAR2(20), object_id NUMBER, "
            "lease_until TIMESTAMP)")


def create(name, run_id, lease_minutes):
    cur.execute(f"CREATE TABLE {name} (n NUMBER)")
    cur.execute("INSERT INTO test_objects SELECT object_name, :run_id, object_id, "
                "SYSTIMESTAMP + NUMTODSINTERVAL(:minutes, 'MINUTE') FROM user_objects WHERE object_name = :tname",
                {"run_id": run_id, "minutes": lease_minutes, "tname": name})
    con.commit()


create("W_RUN41_GW0", "run41", -5)   # its run died before cleaning up
create("W_RUN42_GW0", "run42", 30)   # its run is still working
create("W_RUN40_GW0", "run40", -5)   # recorded, then dropped and created again by hand
cur.execute("DROP TABLE W_RUN40_GW0 PURGE")
cur.execute("CREATE TABLE W_RUN40_GW0 (n NUMBER)")
cur.execute("CREATE TABLE W_PRIYA_COPY (n NUMBER)")  # made by hand, never recorded

cur.execute("SELECT object_name, object_id FROM user_objects WHERE object_type = 'TABLE' "
            "AND object_name LIKE 'W\\_%' ESCAPE '\\' ORDER BY object_name")
for name, object_id in cur.fetchall():
    cur.execute("SELECT run_id, object_id, CASE WHEN lease_until < SYSTIMESTAMP THEN 1 ELSE 0 END "
                "FROM test_objects WHERE name = :tname", {"tname": name})
    record = cur.fetchone()
    if record is None:
        verdict = "no ownership record            kept"
    elif record[1] != object_id:
        verdict = "record names an older object   kept"
    elif not record[2]:
        verdict = f"{record[0]} lease still running     kept"
    else:
        cur.execute(f"DROP TABLE {name} PURGE")
        verdict = f"{record[0]} lease expired, same id  dropped"
    print(f"{name:<13} {verdict}")
