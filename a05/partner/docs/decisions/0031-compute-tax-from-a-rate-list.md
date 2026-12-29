# 0031. Compute tax from a rate list in the export

- Status: Superseded by [0032](0032-carry-the-source-tax.md)
- Date: 2028-07-20

## Context
Finance asked for tax on each line of the partner file.
## Decision
The export computes gst from one rate per subcategory.
## Consequences
The file gains a gst column. Someone must keep the rate list current.
