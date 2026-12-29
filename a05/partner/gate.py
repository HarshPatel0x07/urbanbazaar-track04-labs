"""The audit. Return the reasons to block a candidate file; an empty list lets it through.

extract      the source rows of one business date (doc, order_id, line_no, business_date, gross, gst)
candidate    the rows read back from staging/
last         the rows of the file published now, or None for a first publication
tax_columns  True when this date must carry tax_amount and taxable_amount
"""
from collections import Counter
from decimal import Decimal

OLD = ["order_id", "line_no", "business_date", "gross", "gst"]
NEW = ["tax_amount", "taxable_amount"]


def wanted(line, names):
    """What one source line must look like in the file, taken from its invoice or credit note."""
    sign = -1 if line["doc"] == "credit_note" else 1
    gross, gst = sign * Decimal(line["gross"]), sign * Decimal(line["gst"])
    row = dict(line, gross=f"{gross:.2f}", gst=f"{gst:.2f}", tax_amount=f"{gst:.2f}",
               taxable_amount=f"{gross - gst:.2f}")
    return tuple(row[name] for name in names)


def count(rows, names):
    return Counter(tuple(row.get(name) for name in names) for row in rows)


def problems(extract, candidate, last, tax_columns):
    names = OLD + (NEW if tax_columns else [])
    if not candidate or list(candidate[0]) != names:
        return ["the columns are not " + ",".join(names)]
    reasons = []
    source = Counter(wanted(line, names) for line in extract)
    sent = count(candidate, names)
    missing = sorted((source - sent).elements())
    if missing:
        reasons.append(f"{len(missing)} source lines missing or wrong, first: order {missing[0][0]} "
                       f"line {missing[0][1]}")
    if sent - source:
        reasons.append(f"{sum((sent - source).values())} rows that the source does not support")
    if last is not None and count(last, OLD) - count(candidate, OLD):
        reasons.append("published values of the old columns changed")
    return reasons
