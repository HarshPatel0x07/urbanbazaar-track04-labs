# 0032. Carry the source tax from the invoices

- Status: Accepted
- Date: 2028-11-20
- Supersedes: [0031](0031-compute-tax-from-a-rate-list.md)

## Context
Rates differ by date and price band, so a computed tax can disagree with the invoice.
## Decision
Each line carries the GST that its source invoice charged. Nothing recomputes it.
## Consequences
Figures match invoices. A line without tax must block the file.
