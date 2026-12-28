# Human in the loop

sales-commission-agent recomputes commission and drafts corrections. People decide whether
it's right, and only people change anyone's pay. This page says where a person must decide, what
goes to the review queue and why, how a reviewer approves or changes an exception call, and what
the agent never does on its own.

## Who decides what

| Decision | Who | How |
|---|---|---|
| Confirm `plan_terms.csv` against the signed comp plan, once a plan year and after any plan change | **A comp admin** | Edit the file; every run then checks it against `data/comp_plan_fy2026.md` |
| Tie out the data and recompute every payout line | Python | `commission_audit/`, the same answer to the cent every time |
| Propose a call on each manager's exception request | Claude Code | `/exception-review`, writing `output/exception_calls.csv` |
| Approve, change or reject each exception call | **A member of the Compensation Committee** | Edit the calls, then `python3 -m commission_audit approve output/exception_calls.csv --by "Your Name" --note "..."` |
| Send corrections to payroll before the draft run is paid | **Sales Ops or Payroll** | Outside this repo, from `next_run_corrections.csv` |
| Decide whether and how to recover money already paid | **The Compensation Committee, HR and Payroll** | Outside this repo; the agent only sizes it (plan 10.2) |
| Tell reps and managers the outcome | **Their managers** | Outside this repo; the memo is not addressed to them |

## The four gates, in order

1. **Plan sign-off.** The run stops if `plan_terms.csv` differs from the plan text: a rate, a
   threshold, an accelerator band, a SPIF term or a day count (`TERMS_MISMATCH`).
2. **Exception approval.** Only approved calls change a default. A request with no approved call
   changes nothing and goes to the review queue. Every approval carries the approver's name, the
   date and a note, and is logged.
3. **Review queue cleared.** The memo and the corrections stay marked DRAFT, and the memo names
   the number of open items, until every item is cleared.
4. **Recovery decision.** Recovering pay is governed by wage law, which differs by state. The
   agent sizes recoveries and never schedules a deduction.

## What the agent never does on its own

- **Change payroll.** It writes a corrections file. A person sends approved changes to payroll.
- **Contact a rep or manager.** It drafts a memo for the VP Finance and the Committee.
- **Approve its own calls.** Approval is a separate command a person runs. `/exception-review`
  doesn't run it.
- **Change a deal, an amount or a date.** Claude calls a request allow or reject. The approve step
  refuses a calls file that changes anything but the call, or adds or drops a request.
- **Change the CRM or the plan.** It reads files and writes files.

## What goes to the review queue, and why

`output/<audit date>/review_queue.csv`: stops first, then the largest dollar effect first.

| Flag | When | Why a person looks |
|---|---|---|
| `TERMS_MISMATCH` | `plan_terms.csv` differs from the plan text | The run stops: every rate could be wrong |
| `TIEOUT_FAIL` | A statement line has no deal, customer or invoice behind it, or lines don't add up to the register | The run stops: the inputs are wrong |
| `UNSUPPORTED_PAYMENT` | The register paid more than the statements, such as Dana Ortiz's $750 "per email" | Money left with no line or approval behind it |
| `MISSING_CLAWBACK` | An invoice is 90+ days past due and the draft has no clawback | The draft run will overpay unless corrected |
| `OVERPAID` / `UNDERPAID` | A line differs from the recomputed line by more than $1 | Someone was paid the wrong amount |
| `EXCEPTION_JUDGMENT` | Claude rated a call medium or low, rejected a request, or a request has no approved call | Rejections are where a rep will push back |
| `CREDIT_MISMATCH` | The credited AE isn't the account owner and no reassignment is approved | Pay moves from one person to another |
| `ACCELERATOR_CHANGE` | An AE's accelerator differs once attainment is recomputed | One wrong field costs twice |
| `CLAWBACK_RISK` | A commissioned invoice is 60 to 89 days past due | A clawback comes at the next month-end if it stays unpaid |
| `TIMING` | A line is right in amount but in the wrong run, such as D-309 | Nets to zero, but the wrong run was paid |

## How a reviewer works the exception requests

1. Run `/exception-review` in Claude Code. It writes `output/exception_calls.csv` with the plan
   section, a call, a rating and a reason quoting the plan for each request.
2. Read every call. To change one, edit its `call` (`allow` or `reject`), and if you like its
   `plan_section`, `rating` and `reason`. Leave the request id, deal, type and requested treatment
   as they are.
3. Approve with your name and a note:
   `python3 -m commission_audit approve output/exception_calls.csv --by "Your Name" --note "why"`.
   The calls are saved to `data/approved_exceptions.csv` with your name, the date and the note, and
   each one is added to `data/approval_log.csv` as new, changed (with the previous call) or the
   same. The command won't run without a name.
4. Run `python3 -m commission_audit <audit date>` and work the review queue.
5. Check `tieout.md`: every check at the top should say PASS, or FLAG with an item in the queue.

## How the corrections reach payroll

The agent stops at a draft. Outside this repo: clear the review queue, have the Committee approve
`next_run_corrections.csv`, and send the approved changes to payroll before the draft run is paid.
Past overpayments are not netted against the draft. Whether to recover them, and how, is for the
Compensation Committee, HR and Payroll, with counsel where wage law applies.
