# 0034. Add tax_amount and taxable_amount to the partner file

- Status: Accepted
- Date: 2028-12-18
- Deciders: Neha, Arjun, Rohan
- Builds on: [0032](0032-carry-the-source-tax.md)
- Checked by: `test_tax_columns.py` and `gate.py`

## Context
The partner needs the tax and the amount before tax on each line. Record 0032 says the file carries the tax
that each invoice charged. The partner's loader and Finance read the gst column today.

## Decision
tax_amount is the GST on the source invoice line. taxable_amount is gross minus tax_amount, with two decimals.
gst stays until every reader has moved. TAX_COLUMNS_ENABLED releases the new columns: 30 September 2025 first,
then every date.

## Alternatives considered
Compute the tax from the rate list: July showed that it disagrees with invoices. Rename gst to tax_amount at
once: every reader would have to change on one day. Send a second file: two files can disagree.

## Consequences
The figures match the invoices, and a split that only adds up cannot pass the audit. The file holds one value
twice until gst goes. Neha owns the flag and removes it by 31 March 2029.
