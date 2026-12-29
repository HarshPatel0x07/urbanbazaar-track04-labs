# If the tax columns go wrong

## Stop
Create an empty file named HOLD in the repository folder. publish.py then exits 4 and publishes nothing.

## Check
Run python compare.py and read runs.jsonl. Find the first date whose tax_amount differs from its invoices.

## Roll back
Set TAX_COLUMNS_ENABLED to false in flags.toml. Run python rollback.py with the affected dates, then remove
HOLD. If the code itself is wrong, run the v1.1.0 tag.

## Tell
Send Neha and the partner the dates, the reason, the old and new values and the version. Ask them to replace
the files rather than add them.
