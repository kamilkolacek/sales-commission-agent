# Controls and Risk Memo: Sales Commission Audit Agent

Dec 28, 2026 · Kamil Kolacek

**To:** [Client Name] Internal Audit, the Compensation Committee and the Audit Committee
**From:** Kamil Kolacek
**Re:** Control design of the sales commission audit agent ahead of a pilot

*This memo assesses control design only, on synthetic sample data for the fictional Lumina Streaming Co. It is not an audit opinion, legal advice or wage-law advice.*

The commission audit agent is a reviewer's tool that sits between the commission calculation and payroll. It recomputes every payout line independently from the written plan, the CRM and the cash files, and drafts corrections to the next run. It cannot change payroll, contact a rep or manager, write to the CRM, approve its own judgment or decide on recovering pay. Every exception call reaches the math only after a named person approves it, and the run stops if the plan terms or the input data do not tie. The main residual risks are a wrong reading of the plan that a reviewer accepts, an approver's name that is typed rather than tied to a login, plan terms that must be kept current by hand, and pay data that is confidential and is partly sent to an AI model in the judgment step.

## Where the agent sits in the commission cycle

The agent does not replace the commission calculation, which stays with Sales Ops. It adds an independent recompute before each run is paid, and a look back at runs already paid.

| Step | Who | What happens | Stops the run if |
| --- | --- | --- | --- |
| 1. Plan terms check | Python | Looks up every rate, threshold, accelerator band, SPIF term and day count in the plan section it names | Any term differs from the plan text (TERMS_MISMATCH) |
| 2. Tie-out | Python | Every statement line ties to a deal and an AE, every deal to a customer, every first invoice to the cash files; statements add up to the payroll register | A link is missing (TIEOUT_FAIL). A register amount no statement supports goes to the queue |
| 3. Plan defaults | Python | Deal type, credit, rate, base, booking date and both payout runs for every deal, with the plan rule behind each change from the CRM | Not a stop |
| 4. Exception judgment | Claude Code | Names the plan section that decides each manager request, calls it allow or reject, quotes the section, rates itself | Not a stop; output is a proposal only |
| 5. Approval | A Compensation Committee member | Reads, changes and approves each call; the approval is logged | No name is given |
| 6. Calculation and comparison | Python | Payout halves from cash, quota credit, accelerators, SPIFs, clawbacks; every line compared with payroll | Corrections that do not turn the draft into the recomputed run |
| 7. Draft and queue | Python | Findings, AE summary, corrections to the draft run, review queue, memo marked DRAFT, tie-out | Not a stop |
| 8. Correct and recover | Sales Ops, Payroll, the Committee, HR | Approve and send corrections before the run is paid; decide on any recovery with counsel | Outside the agent |

## Control matrix

| Objective | Risk | Control in the agent | Control the client adds | Evidence |
| --- | --- | --- | --- | --- |
| Correct plan terms | A rate, band, threshold or SPIF term is typed wrong, or a plan change is missed | Every run checks the 20 terms against the plan text and stops on any difference | A comp admin confirms the terms file each plan year and after any plan change | plan_terms.csv, tieout.md |
| Complete and accurate inputs | The audit uses a CRM export, statement or register that does not tie | Required tie-outs on every link; any failure stops the run | Sales Ops confirms the files are the run's final statements and register | tieout.md |
| Plan definitions followed | The CRM's field is used where the plan names another | Base is first-year ACV at contract price, not TCV or list; booking is countersignature, not close date; an affiliate is an expansion; credit goes to the account owner; renewals earn no quota credit | Comp admin confirms the field mapping when the agent is set up for a new plan or CRM | findings.csv plan_rules column |
| Valid exceptions | A manager's request is granted by habit and becomes a precedent | Each call must name a plan section and quote it; rejections and medium or low calls go to the queue; unapproved requests change nothing | A Committee member reads every call; managers are told the outcome by their own leaders | exception_calls.csv, approved_exceptions.csv, review_queue.csv |
| Authorization | Claude's calls are used without review | Approval is a separate command that will not run without a name; running the audit approves nothing | Approver is not the preparer; write access to approval files is restricted | approved_exceptions.csv, approval_log.csv |
| Judgment cannot change the numbers | The AI step alters a deal, amount or date, or adds or drops a request | The approve step refuses a calls file that changes anything but the call, or adds or drops a request; a call edited after approval counts as unapproved | None needed | Tests in test_review.py |
| Clawbacks on time | Commission stays paid on an invoice 90 or more days past due | Clawbacks tested at every month-end from AR aging; invoices 60 to 89 days past due flagged as risk | AR aging export is taken at the same month-end as the audit | review_queue.csv, tieout.md |
| Corrections are complete | The corrections file does not fix the whole draft | The run stops unless applying the corrections gives the recomputed draft for every AE | Payroll confirms the corrected run total before paying | next_run_corrections.csv, tieout.md |
| Unsupported payments found | Pay goes out with no statement line or approval behind it | Statements are tied to the register per AE per run; any difference is UNSUPPORTED_PAYMENT | Payroll keeps the approval for every manual adjustment | tieout.md, review_queue.csv |
| No unauthorized pay change | A correction reaches payroll, or a rep, before review | Files only; no connection to payroll, the CRM or email. The memo says DRAFT and is addressed to the VP Finance and the Committee, never to a rep | Corrections go to Payroll through the existing approval path | audit_memo.md |
| Lawful recovery | An overpayment is deducted in a way wage law does not allow | The agent sizes recoveries and never schedules a deduction; past overpayments are not netted against the draft | The Committee, HR and Payroll decide with counsel, by state | audit_memo.md |

## Segregation of duties

| Role | Does | Must not |
| --- | --- | --- |
| Comp admin | Keeps the plan terms file current with the signed plan and any change | Approve exception calls in the same cycle as a terms change |
| Preparer (commission analyst or FP&A) | Gathers inputs, runs the audit and the judgment step, works the review queue | Approve the exception calls alone, or calculate the run being audited |
| Approver (Compensation Committee member) | Reviews every exception call and the queue; runs the approve step | Prepare the same cycle's calls |
| Payroll | Applies approved corrections before the run is paid | Change a run from the agent's draft without Committee approval |
| Committee, HR and counsel | Decide on recovering amounts already paid | Delegate the recovery decision to the agent |

## Data handling

| Step | Where it runs | What leaves the machine |
| --- | --- | --- |
| Terms check, tie-out, defaults, calculation, corrections, memo, approval | Locally, standard-library Python, no network calls, no API key | Nothing |
| Judgment step (Claude Code /exception-review) | Claude Code session on the same machine | The comp plan, the managers' requests with their reasons, and the deal, customer and invoice records the calls need, which include AE names and deal values. Sent to Anthropic's model under the client's Claude account terms |

Commission and pay data are confidential, and a manager's reason for a request can mention a person's leave or performance. Before real data goes through the judgment step, the client should confirm that its AI policy and its employee data rules allow it. Real plans, statements, registers and outputs belong in a private copy of the repository, never the public one.

## Audit trail

| Recorded today | File |
| --- | --- |
| The terms check and every tie-out, pass, flag or fail | tieout.md |
| Claude's plan section, call, self-rating and quoted reason for each request | exception_calls.csv |
| Each approved call with the approver's name, date and note | approved_exceptions.csv |
| One line per call per approval: time, approver, previous and new call, and whether it was new, changed or unchanged | approval_log.csv |
| Every payout line: paid, recomputed, difference, flag and each plan rule behind it | findings.csv |
| Per AE: quota, credit and attainment both ways, accelerators, paid against the plan | rep_summary.csv |
| Every change the draft run needs, with its plan section, checked to tie | next_run_corrections.csv |
| Every item a person must clear, stops first, then by dollar effect | review_queue.csv |

## AI-specific risks

| Risk | How it could happen | Mitigation in the design | Residual risk |
| --- | --- | --- | --- |
| Wrong reading of the plan | Claude names the wrong section, or reads a section too broadly | Every call quotes the section; every rejection and every medium or low call goes to the queue; a person approves each call | A confident wrong call that the reviewer accepts. The comp admin should check calls closely in the first cycles |
| Instructions hidden in data | A manager's reason contains text meant to steer Claude | Claude cannot change a deal, amount or date, or add or drop a request; every call is visible and approved | Low, since nothing is paid or sent; reviewers should flag any reason that reads like an instruction |
| Spreadsheet formulas in text | A reason or customer name starting with =, +, - or @ runs as a formula when a CSV is opened | Text cells starting with those characters, a tab or a carriage return get a leading apostrophe in every output CSV | Low |
| Different calls between runs | A new judgment run reads a section differently | Approved calls are saved and reused; the log records any change and the previous call | Keep each cycle's approved calls with the run evidence |
| Overstated accuracy | Sample results are read as a promise | The 10 of 10 sample result is labeled a ceiling because the saved calls were made after the answer key was seen | A pilot's blind test on the client's own paid quarter is the real measure |

## Gaps and remediation

| Gap | Status | Control now | Next step | Needed by |
| --- | --- | --- | --- | --- |
| Approver's name is typed, not tied to a login | Open | Approval needs a name, and every approval is logged | Restrict write access to the approval files, or tie approval to a login | Production |
| Plan terms are typed by hand from the plan | Open | Every run checks the terms file against the plan text | Comp admin signs off the file per plan year; keep plan changes as dated versions | Pilot |
| One plan, no mid-year changes | Open | The terms check stops a run if the plan text changes | Support several plans and dated plan versions | Production |
| Invoices are per customer, not per contract, in the sample | Sample only | The first monthly invoice after a deal's start stands in for the contract's first invoice | On client data, map invoices to contracts in the ERP export | Pilot |
| Reinstatement and cancellation clawbacks are not tested | Open | Not in the sample data; noted in the memo | Add reinstatement (plan 9.3) and cancellation (plan 9.2) once the client's data carries them | Pilot |
| Run outputs are overwritten when an audit date is rerun | Open | Outputs go to a folder per audit date | Archive each final run with the Committee's approval | Pilot |
| Recovery of overpaid commission | Out of scope by design | The agent sizes it and recommends nothing | The Committee, HR and counsel set a recovery policy by state | Before the first live finding |
