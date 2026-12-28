# Overview and Instructions: Sales Commission Audit Agent

Dec 28, 2026 · Kamil Kolacek

*A guide for the team that runs the agent each month: what it does, what to prepare, how to run it, how to review what it produces and how the corrections reach payroll. Every example uses the synthetic sample data for the fictional Lumina Streaming Co.*

## What it is

The sales commission audit agent recomputes every commission payout line from the written comp plan, the CRM and the cash ledger. It compares each line with what payroll paid or drafted, flags each one that differs, drafts the corrections to the next run before it is paid, and sizes clawbacks from AR aging. It writes a draft memo for the VP Finance and the Compensation Committee.

- **Python does the math**: tie-outs, the plan's defaults on every deal, payout halves, quota credit, accelerators, SPIFs, clawbacks and the line-by-line comparison. Same answer to the cent every time.
- **Claude Code does the judgment**: it reads each sales manager's exception request, names the plan section that decides it, and proposes allow or reject with a quoted reason.
- **People decide**: a Compensation Committee member approves every call, Payroll applies the approved corrections, and the Committee, HR and counsel decide on any recovery.

## Who does what each month

| Role | Each month |
| --- | --- |
| Comp admin | Confirms the plan terms file once per plan year and after any plan change |
| Preparer (commission analyst or FP&A) | Gathers the inputs after the draft run is built, runs the audit and /exception-review, works the review queue |
| Approver (Compensation Committee member) | Reads every exception call, changes any it disagrees with, approves with a name |
| Payroll | Applies the approved corrections before the run is paid |
| Committee, HR and counsel | Decide on amounts already paid, and who tells which rep |

## When to run it

Run it once a month, after the month-end AR aging is final and the next draft run exists, and before payroll pays that run. On the sample, the audit date is Oct 31, 2026 and the draft is the Nov 15 run. Each run also looks back at every paid run on the statements, so the first run on a client's data shows any overpayments already made.

## What to prepare

All inputs are CSV or Markdown files in `data/`. On a real engagement they live in a private copy of the repository.

| File | What it holds | Where it usually comes from |
| --- | --- | --- |
| `comp_plan_fy2026.md` | The signed comp plan as text, by section | The plan document |
| `plan_terms.csv` | Every rate, threshold, accelerator band, SPIF term and day count as a row, with its section | Typed once from the plan; checked against it every run |
| `reps.csv` | Each AE: hire date, annual quota, territory | HR and Sales Ops |
| `bookings_crm.csv` | Closed-won deals: ACV, TCV, list ACV, close and countersignature dates, start date, split, Deal Desk ticket, first invoice | A CRM report, for example Salesforce |
| `customer_master.csv`, `new_customers.csv` | Account owner of record and parent account | The CRM's account object |
| `payment_history.csv`, `ar_aging.csv`, `new_logo_invoices.csv`, `disputes.csv` | Paid dates, open invoices at the month-end, disputes | The ERP or billing system |
| `comp_exceptions_requested.csv` | Each manager's request, with who asked, when and why | The exception request log or inbox |
| `commission_statements.csv`, `payroll_register.csv` | Every payout line paid or drafted, and the totals per AE per run | The commission tool and payroll |

## How to run it

You need Python 3.10 or later and Claude Code. There is nothing to install.

```
# 1. Get the code
git clone https://github.com/kamilkolacek/sales-commission-agent.git
cd sales-commission-agent

# 2. Let Claude Code judge the managers' requests (writes output/exception_calls.csv)
claude
> /exception-review

# 3. Read the calls, edit any you disagree with, then approve them with your name
python3 -m commission_audit approve output/exception_calls.csv --by "Your Name" --note "Q3 review"

# 4. Run the audit at the month-end
python3 -m commission_audit 2026-10-31
```

To see a full run on the sample data without steps 2 and 3, use the reviewed sample calls:

```
python3 -m commission_audit 2026-10-31 --approved examples/sample-run/approved_exceptions.csv
```

## The six files it writes

Each run writes to `output/<audit date>/`.

| File | Read it for |
| --- | --- |
| `tieout.md` | Start here. Every check at the top must say PASS, or FLAG with an item in the queue |
| `review_queue.csv` | Every item a person must clear, stops first, then the largest dollar effect |
| `findings.csv` | One row per payout line: paid against recomputed, the difference, a flag and every plan rule behind it |
| `rep_summary.csv` | Per AE: quota credit and attainment the plan's way and as payroll paid it, accelerators, paid against the plan |
| `next_run_corrections.csv` | Every change the draft run needs, one line each with its plan section; checked to give the recomputed total |
| `audit_memo.md` | The DRAFT memo for the VP Finance and the Committee: totals, findings, corrections, exception calls, clawbacks, open questions |

## How to review

Work in this order. On the sample, the queue for Oct 31, 2026 has 26 items.

1. **Tie-out.** Open `tieout.md`. If the terms check or any tie-out failed, the run stopped; fix the input and run again.
2. **Exception calls.** For each line in `exception_calls.csv`, read the quoted plan section. Change the `call` column if you disagree (allow or reject), and the section, rating and reason if you like. Never change the request id, deal, type or requested treatment; the approve step refuses a file that does.
3. **Approve.** Run the approve command with your name and a note. Only approved calls change a default; a request with no approved call changes nothing.
4. **Queue.** Clear each item in `review_queue.csv`. The flags tell you what to do:

| Flag | What to do |
| --- | --- |
| TERMS_MISMATCH, TIEOUT_FAIL | The run stopped. Fix the terms file or the input |
| MISSING_CLAWBACK | Add the clawback to the draft run before it is paid |
| OVERPAID, UNDERPAID | Correct the line; any amount already paid is for the Committee, HR and Payroll |
| ACCELERATOR_CHANGE | Correct the accelerator; check the attainment both ways in `rep_summary.csv` |
| CREDIT_MISMATCH | Move the credit to the account owner, or attach an approved reassignment |
| TIMING | Move the line to the run it belongs in |
| UNSUPPORTED_PAYMENT | Find the approval behind the payment, or treat it as an overpayment |
| CLAWBACK_RISK | Watch the invoice; tell the AE's manager |
| EXCEPTION_JUDGMENT | Confirm a medium or low call; have the manager told the outcome |

5. **Read the memo.** Check that its totals match `findings.csv` and that it still says DRAFT with the number of open items.

## How the corrections reach payroll

The agent stops at a draft. Outside the agent, the company:

1. Clears every item in the review queue.
2. Has the Committee approve `next_run_corrections.csv`.
3. Sends the approved changes to Payroll before the draft run is paid, and confirms the corrected run total. On the sample, the Nov 15 run goes from $22,260 to $5,328.
4. Decides separately whether to recover amounts already paid. Past overpayments are never netted against the draft. Recovering commission is governed by wage law, which differs by state, so HR and counsel take part.
5. Has managers tell their reps the outcome. The memo is not addressed to a rep.

## Setting it up for a new plan

1. Replace `comp_plan_fy2026.md` with the new plan's text, section by section.
2. Type the plan's terms into `plan_terms.csv` and have the comp admin confirm them. Every run checks them against the plan text.
3. Check the definitions the code follows against the new plan: the commission base, the booking date, what counts as an affiliate, who gets credit, how splits work, which deals earn quota credit, payout timing and the clawback rule. Where they differ, the code needs a change before the first live month.
4. Map the CRM and ERP exports to the input files, including how invoices tie to contracts.
5. Run the last paid quarter as a blind test and walk every finding with the comp admin before going live.

## Limits

- It does not change payroll, contact anyone or write to the CRM or the plan.
- It does not read a plan PDF; the terms are typed and then checked against the text.
- It handles one plan per run and no mid-year plan changes yet.
- It does not decide on recovering pay and gives no wage-law advice.
- The sample exception result, 10 of 10, is a ceiling: the saved calls were made in a session that had seen the answer key.
