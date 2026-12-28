"""Three billed lines. Each must find exactly one rate."""
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


@pytest.mark.parametrize("subcat, sold_on, price, rate", [
    (8, "2025-09-22", 24.00, 5),    # line 244272-11, the first day of the new rates
    (8, "2025-09-30", 44.00, 5),    # order 250000, line 1
    (39, "2025-09-21", 999.00, 5),  # below the old price limit
], ids=["244272-11", "250000-1", "39-under-limit"])
def test_one_rate_per_line(db, request, subcat, sold_on, price, rate):
    name = "rates_fixed.sql" if request.config.getoption("--fixed") else "rates.sql"
    cur = db.cursor()
    cur.execute((ROOT / name).read_text(encoding="utf-8"), {"subcat": subcat, "sold_on": sold_on, "price": price})
    assert [Decimal(str(row[0])) for row in cur.fetchall()] == [Decimal(rate)]
