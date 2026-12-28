"""Store an empty string, a NULL and a value, then count them each way, on both engines."""
from engines import connect

QUERIES = {"'' IS NULL": "SELECT CASE WHEN '' IS NULL THEN 1 ELSE 0 END",
           "code = ''": "SELECT COUNT(*) FROM codes WHERE code = ''",
           "code IS NULL": "SELECT COUNT(*) FROM codes WHERE code IS NULL"}

print(f"{'engine':<8}" + "".join(f"{label:<14}" for label in QUERIES))
for engine in ("sqlite", "oracle"):
    con = connect(engine)
    cur = con.cursor()
    cur.execute("CREATE TABLE codes (code VARCHAR(10))")
    cur.executemany("INSERT INTO codes VALUES (:code)", [{"code": ""}, {"code": None}, {"code": "GST5"}])
    answers = []
    for label, sql in QUERIES.items():
        if engine == "oracle" and label == "'' IS NULL":
            sql += " FROM dual"
        cur.execute(sql)
        answers.append(cur.fetchone()[0])
    print(f"{engine:<8}" + "".join(f"{value!s:<14}" for value in answers))
    cur.execute("DROP TABLE codes")
    con.close()
