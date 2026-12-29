# ub_partner

The partner file job, version 1.1.0. `incoming/DATE/extract.csv` holds one business date of the frozen copy.
`published/partner_DATE.csv` is what the partner downloads. Neha wants two new columns, tax_amount and
taxable_amount. A coding assistant drafted them in `ub_partner/job.py`.

    python compare.py                          each published file beside its source
    python -m pytest -q test_tax_columns.py    the tests of the new columns
    python publish.py 2025-09-30               publish one date
    python backfill.py 2025-10-01 2025-10-03   publish a range
    python rollback.py 2025-09-30              put single dates back
    python make_release.py                     build the release file and print its digest

To finish: fix the draft, its test and the audit; update the contract; write record 0034, the runbook and PR.md;
release 1.2.0 with the flag off; publish 30 September first, then the other dates; rehearse a rollback; fill
release.json and answers.txt.
