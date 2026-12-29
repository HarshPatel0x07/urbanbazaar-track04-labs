# Add tax_amount and taxable_amount to the partner file

## What changed
build adds tax_amount and taxable_amount behind TAX_COLUMNS_ENABLED. gate.py compares every new value with its
invoice. The partner_file contract moves to version 2.

## Why
The partner asks for the tax and the amount before tax on each line. Record 0034 holds the choice.

## Reconciliation result
3,020 lines on four business dates: tax_amount totals Rs 175,373.67, equal to the source invoices. The draft's
flat 18% would have reported Rs 307,422.31.

## Test result
pytest: 4 passed. The audit blocks a rate-based value, a swap, a one-paisa gap and a missing column.

## Who is affected
Finance and the partner's loader. Readers of gst see no change. A loader that rejects new columns moves first.

## How to roll back
Set the flag off, run rollback.py for the affected dates and, if the code is wrong, run v1.1.0.

## Risk
High: a statutory amount on every line, read by the partner.

## Decision record
docs/decisions/0034-add-tax-and-taxable-columns.md
