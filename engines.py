"""One place that opens a connection, so every test can run on either engine."""
import os
import sqlite3


def connect(engine):
    if engine == "sqlite":
        return sqlite3.connect(":memory:")
    import oracledb
    oracledb.defaults.fetch_decimals = True
    return oracledb.connect(user=os.environ["APP_USER"], password=os.environ["APP_PASSWORD"],
                            dsn="127.0.0.1:1521/FREEPDB1")
