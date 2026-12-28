"""A fresh table of tax rules for every test, on whichever engine --engine names."""
import csv
from pathlib import Path

import pytest

from engines import connect

CREATE = ("CREATE TABLE tax_rules (subcategory_id NUMERIC(6), min_unit_price NUMERIC(12,2), "
          "max_unit_price NUMERIC(12,2), gst_rate_pct NUMERIC(5,2), valid_from VARCHAR(10), valid_to VARCHAR(10))")
INSERT = ("INSERT INTO tax_rules VALUES (:subcategory_id, :min_unit_price, :max_unit_price, "
          ":gst_rate_pct, :valid_from, :valid_to)")


def pytest_addoption(parser):
    parser.addoption("--engine", default="sqlite", choices=["sqlite", "oracle"])
    parser.addoption("--fixed", action="store_true", help="repaired query, empty fields loaded as NULL")


@pytest.fixture
def db(request):
    engine, fixed = request.config.getoption("--engine"), request.config.getoption("--fixed")
    con = connect(engine)
    cur = con.cursor()
    cur.execute(CREATE)
    with open(Path(__file__).parent / "tax_rules.csv", newline="", encoding="utf-8") as f:
        rows = [{k: None if fixed and v == "" else v for k, v in row.items()} for row in csv.DictReader(f)]
    cur.executemany(INSERT, rows)
    yield con
    con.cursor().execute("DROP TABLE tax_rules" + (" PURGE" if engine == "oracle" else ""))
    con.close()
