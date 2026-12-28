# CLAUDE.md

Notes for Claude Code when working in this repo.

## What this project is

sales-commission-agent recomputes every commission payout line for Lumina Streaming Co.
(a made-up demo company) from the written comp plan, the CRM and the cash ledger, flags each line
payroll got wrong, and drafts the corrections before the next run is paid. It never changes
payroll, messages a rep or manager, or writes to the CRM.

Split of work:
- **Plain Python** does the commission math and the tie-outs.
- **Claude Code** judges sales managers' exception requests against the plan.
- **A person** approves every call and every recovery.

## The main rule: commission follows the plan document, not the CRM's field names

Every figure follows `data/comp_plan_fy2026.md`, even where a CRM field looks like the obvious
answer. In the sample plan that means:

- **The base is first-year ACV at the contract price** (2.1), the `acv` column. Never `tcv`
  (two-year deals) and never `list_acv` (list price before discount).
- **The booking date is the countersignature date** (2.5), `signature_date`. Never `close_date`.
  An early renewal signed more than 90 days before its start books at the start date (5.2).
- **An affiliate is the same customer** (2.3). A "New logo" whose account has a
  `parent_customer_id` is an expansion.
- **Credit goes to the account owner** in the customer master (4.2), not the CRM's `rep_id`,
  unless an approved reassignment exists. A split that doesn't total 100% divides equally (4.3).
- **Renewals earn commission but no quota credit** (4.1).
- **Half is paid after booking, half after the first invoice is paid** (8.2, 8.3). Clawback when
  any invoice under the contract is 90+ days past due at a month-end (9.1).
- **Never copy answers from `data/answer_key_*.csv`** into the code or into Claude's exception
  calls. The answer keys are only for scoring.

## The cash data is per customer, not per contract

The four DSO files (`customer_master.csv`, `payment_history.csv`, `ar_aging.csv`,
`disputes.csv`) bill each customer once a month. So "the first invoice under the contract" is the
`first_invoice_id` named in `bookings_crm.csv`, and "invoices under the contract" are that
customer's invoices from that date on (`data.invoices_under_contract()`). `ar_aging.csv` is a
snapshot at Oct 31, 2026: an invoice in it is open at every month-end up to then.

## House style

- Standard-library Python only (no pip installs), tests with `unittest`.
- Keep the code short, with plain comments. The owner is a finance person, not a full-time
  Python developer.
- All data is synthetic. Never add real comp plans, quotas, pay, names of real people, keys or
  tokens.
- Output CSVs go through `safe_csv.py` so a cell can't run as a spreadsheet formula.

## Folder layout

```
commission_audit/     the Python package
  data.py             load the CSVs, merge customers and invoices, invoice status at a month-end (stage 1)
  tieout.py           stage 1 checks: files, deals, customers, first invoices, statements vs register
  terms.py            plan_terms.csv, checked against the plan's own words (stage 2)
  calc.py             the plan's defaults per deal: type, credit, rate, base, booking date, payout runs (stage 2)
  review.py           checks Claude's exception calls, the approve step, the review queue (stage 3)
  payout.py           payout runs, quota credit, accelerators, SPIFs, clawbacks; compares every
                      line with payroll and writes findings.csv and rep_summary.csv (stage 4)
  memo.py             next_run_corrections.csv (checked to tie) and audit_memo.md (stage 5)
  safe_csv.py         escapes text that could run as a spreadsheet formula in output CSVs
  __main__.py         command line: python3 -m commission_audit 2026-10-31, and approve
.claude/commands/
  exception-review.md the /exception-review judgment step (stage 3)
examples/sample-run/
  exception_calls.csv      one reviewed set of Claude Code's calls, so tests never call Claude
  approved_exceptions.csv  those calls after the approve step (approver "Demo Reviewer")
  approval_log.csv         the matching log
  2026-10-31/              a full run on those calls (a test checks it matches a fresh run)
tests/                unittest tests, one file per stage
  test_data.py        stage 1 (scope tests 1 and 3)
  test_calc.py        stage 2 (scope tests 2 and 4)
  test_review.py      stage 3 (scope test 5), the approve step, only approved calls count
  test_payout.py      stage 4 (scope tests 6, 7 and 8), the review queue, the command line
  test_memo.py        stage 5 (scope test 9), formula escaping, the saved sample run
  helpers.py          test-only: reads the answer keys (the package never does)
data/                 synthetic sample data and answer keys (see data/README.md)
tools/                scripts that built the sample data and the answer keys
output/               files the agent writes (not committed)
data/approved_exceptions.csv, data/approval_log.csv   written by the approve step (not committed)
```

## Commands

```bash
python3 -m unittest discover tests -v      # run all tests
python3 -m commission_audit 2026-10-31     # terms check, load, tie out, write output/2026-10-31/
python3 -m commission_audit 2026-10-31 --approved examples/sample-run/approved_exceptions.csv
python3 -m commission_audit approve output/exception_calls.csv --by "Name" --note "why"   # after a person reviews
python3 tools/reference_calc.py            # rebuild the answer keys from the data files alone
```

## Results on the sample data (Oct 31, 2026 audit)

Paid runs Jul 15 to Oct 15: paid 222,972, plan allows 193,282, net over 29,690. Nov 15 draft:
22,260 against 5,328, net over 16,932, most of it the missing 16,500 Horizon Sports clawback (D-201).
All five runs: 245,232 against 198,610, net over 46,622. D-302 (Summit Airlines) is the one
clawback risk, 77 days past due.

## Stage 1 findings on the sample data

- Every link ties: 54 statement lines, 31 deals, 25 customers, 30 first invoices. D-319 has no
  first invoice because it starts Jan 1, 2027.
- Dana Ortiz's Oct 15 register total is $750 higher than her statement lines, "per email". That's
  UNSUPPORTED_PAYMENT, a review-queue item, not a stop.

## Stage 2 rules

- `terms.check_terms()` looks each term up in the plan section it names, in the way the plan writes
  it (8% as "8%", 90 days as "90 days", the SPIF window as "July 1, 2026"). Any term the text
  doesn't support raises TermsMismatch and the run stops before any math.
- `calc.apply_defaults()` returns one credit line per deal per AE, each with the plan rules
  (code, section, reason) behind every change from the CRM.
- An exception request changes a default only through an approved `allow` call.

## Stage 4 rules

- The audit window runs from the first run on the statements to the run after the audit date
  (Jul 15 to Nov 15, 2026; Nov 15 is the draft). Clawbacks are tested at every month-end whose next
  run is in the window (Jun 30 to Oct 31).
- A quarter's accelerators are audited only when every month of the quarter pays its booking half
  inside the window and the quarter has ended: Q3 2026 for the sample. Q2 was settled earlier.
- Quota credit is new logo and expansion ACV only, by plan booking date. A ramp quota applies in an
  AE's first full quarter; an AE hired after a quarter's first day has no quota for it.
- A clawback takes back everything the plan paid on the deal up to that month-end, in the next run,
  and holds the collection half from then on. CLAWBACK_RISK is 60 to 89 days past due at the audit
  date. Reinstatement (9.3) and cancellation clawbacks (9.2) need data the sample doesn't have.
- A difference over $1 is a finding (`payout.THRESHOLD`). Each finding's flag is the most specific
  one: MISSING_CLAWBACK, ACCELERATOR_CHANGE, CREDIT_MISMATCH, TIMING, then OVERPAID or UNDERPAID.
- `attainment_as_paid` in rep_summary.csv is payroll's own view: credited ACV on its booking-half
  lines for the quarter's bookings (renewals included) over the standard quarterly quota.

## The corrections and the memo (stage 5)

- `next_run_corrections.csv` covers the draft run only: ADD, CHANGE or REMOVE per line, with the
  plan sections. The run stops (exit 3) if applying them doesn't give the recomputed draft, per AE.
  It never nets past overpayments against the draft.
- `audit_memo.md` starts "DRAFT: FOR REVIEW BY THE COMPENSATION COMMITTEE", is addressed to the VP
  Finance and the Committee, and is never addressed to a rep. Every figure comes from findings.csv.
  It sizes recoveries and recommends nothing about deductions (plan 10.2, wage law).

After changing code that alters any output, rerun the sample so the saved files stay current:
`python3 -m commission_audit 2026-10-31 --approved examples/sample-run/approved_exceptions.csv --out examples/sample-run`

## The judgment step (/exception-review)

Claude Code names the plan section that decides each manager request, calls it allow or reject,
rates itself high, medium or low, and quotes the section in a one-line reason, writing
`output/exception_calls.csv`. It never changes a deal, an amount or a date, and never adds or drops a
request; the approve step refuses a file that does. Only a person (a member of the Compensation
Committee) runs the approve step. calc.py uses only approved calls; a request with no approved call
changes nothing and goes to the review queue. Rejections and medium or low calls go to the queue too.
The package never reads an answer key; tests read them through `tests/helpers.py`.
