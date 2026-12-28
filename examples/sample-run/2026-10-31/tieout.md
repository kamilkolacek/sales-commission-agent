# Tie-out: commission audit at 2026-10-31

Synthetic demo data for Lumina Streaming Co. A FAIL stops the run; a FLAG goes to the review queue.

| Check | Result | Detail |
|---|---|---|
| Every input file loads | PASS | 13 files |
| Every statement line ties to a deal and an AE | PASS | 54 lines |
| Every deal ties to a customer and an AE | PASS | 31 deals, 25 customers |
| Every first invoice ties to the invoice files | PASS | 30 first invoices found; no invoice yet for deals starting after 2026-10-31: D-319 |
| Every exception request ties to a deal | PASS | 10 requests |
| Statements add up to the payroll register | FLAG | 1 unsupported payment(s) |

## Statements add up to the payroll register: FLAG

- 2026-10-15 R-03: register 6,820.00, statements 6,070.00, 750.00 unsupported (includes manual adjustment 750.00 per email)

## Plan terms

- PASS: 20 terms in plan_terms.csv match comp_plan_fy2026.md

## Totals

- paid runs: paid 222,972.00, plan allows 193,282.00, net over 29,690.00 (over 32,090.00, under 2,400.00)
- draft: paid 22,260.00, plan allows 5,328.00, net over 16,932.00 (over 21,732.00, under 4,800.00)
- all: paid 245,232.00, plan allows 198,610.00, net over 46,622.00 (over 53,822.00, under 7,200.00)

## Draft run corrections

- PASS: 8 corrections turn the draft into the recomputed run (22,260.00 to 5,328.00)

## Clawbacks

- D-201: INV-1018-202606 107 days past due at 2026-10-31; 16,500.00 recovered in the 2026-11-15 run
- D-202: INV-1005-202606 108 days past due at 2026-10-31; 1,440.00 recovered in the 2026-11-15 run
- D-307: INV-1013-202607 91 days past due at 2026-10-31; 432.00 recovered in the 2026-11-15 run

## Clawback risk (60 to 89 days past due)

- D-302: INV-1006-202607 77 days past due
