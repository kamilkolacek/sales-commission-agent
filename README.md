# sales-commission-agent

![python](https://img.shields.io/badge/python-3.10%2B-blue)
![dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
![license](https://img.shields.io/badge/license-MIT-lightgrey)

**An open-source Claude Code agent that recomputes every sales commission payout line from the written comp plan, the CRM and the cash ledger, flags each line payroll got wrong, and drafts the corrections before the next run is paid. It ties statements to the payroll register, judges sales managers' exception requests against the plan, sizes clawbacks from AR aging, and drafts a memo for the VP Finance and the Compensation Committee.**

Part of a series of finance agents. All data is synthetic, for the fictional **Lumina Streaming Co.** and a made-up FY2026 Account Executive compensation plan.

> Python does the math. Claude does the judgment. A person approves every exception call and every recovery. Nothing is sent to payroll, a rep or the CRM.

## Watch it run

[**Sales Commission Agent Step-by-Step Video**](media/Sales%20Commission%20Agent%20Step-by-Step%20Video.mp4): a narrated, 2 minute 19 second walkthrough of one audit run on the sample data, step by step: tie-out, the plan's rules on every deal, Claude's exception calls, quota credit, clawbacks, the payroll check, and the corrections and memo. The screens are mock-ups of the repo's synthetic sample data, and every figure comes from a run of the code. The voice is Kokoro (open source, Apache 2.0). For a 30-second overview, see [Media](#media).

---

## The problem

Commission is one of a sales company's largest variable costs, and every line of it is calculated by a spreadsheet or a rules engine someone set up two plans ago. Sales Ops pulls closed-won deals from the CRM, applies the plan, and payroll pays what the spreadsheet says. Nobody recomputes it independently, because the plan rules sit in a PDF and the data sits in three systems. The arithmetic is easy. These parts are not:

- **The right field is rarely the obvious one.** The CRM shows close date, list price and total contract value. The plan pays on countersignature date, contract price and first-year ACV.
- **One wrong field costs twice.** A deal paid on two-year TCV is overpaid once in commission and again in quota attainment, which can push a rep into an accelerator band they never earned.
- **Payout depends on cash.** Half of each deal is paid only after the customer pays, and commission is clawed back when an invoice goes 90 days past due. That means reading AR, which the commission spreadsheet never sees.
- **Managers ask for exceptions.** Split overrides, deal type changes, SPIF claims and clawback waivers arrive by email. Each needs a call against the plan, and a request granted by habit becomes a precedent.

## Results on the sample data

Lumina's Jul 15 to Oct 15 commission runs as paid, plus the Nov 15 run as payroll drafted it, scored against the answer keys in [`data/`](data/):

| Check | Result |
|---|---|
| Exception calls (allow or reject, with the plan section) | **10 of 10** match, including all eight rejections |
| Plan defaults on every deal (type, credit, rate, base, booking date, payout runs) | **31 of 31** deals match |
| Q3 quota credit, attainment and accelerators | **5 of 5** AEs match; only Alex Moreno earns one, **$480** at 116% of his ramp quota |
| Clawbacks at Oct 31 | **3 of 3** found: Horizon Sports **$16,500**, Polaris Fitness **$1,440**, Orchid Wellness **$432** |
| Every payout line, paid or drafted | **61 of 61** match |
| Paid runs, Jul 15 to Oct 15 | **$222,972** paid against **$193,282** the plan allows: **$29,690** over, 13% |
| Nov 15 draft | **$22,260** drafted against **$5,328**: **$16,932** over, fixed by 8 corrections |

What the judgment step is worth, on the same numbers:

| Approach | Paid Jul 15 to Nov 15 | Against the plan |
|---|---:|---|
| Pay what payroll paid and drafted | $245,232 | $46,622 too much |
| Apply the plan's rules, but grant every manager request | $209,470 | $10,860 too much |
| **This agent: plan rules and the right call on each request** | **$198,610** | **Matches the answer key** |

The sample has 13 planted errors, so its error rate is far above a typical company's. The point is which rules break. The saved calls in [`examples/sample-run/exception_calls.csv`](examples/sample-run/exception_calls.csv) were made in a Claude Code session that had seen the answer key, so treat 10 of 10 as a ceiling. A fresh `/exception-review` run is the honest test.

---

## 2-minute quick start

**You need:** Python 3.10+ and [Claude Code](https://docs.claude.com/en/docs/claude-code/overview). No packages to install (standard library only).

```bash
# 1. Get the code
git clone https://github.com/kamilkolacek/sales-commission-agent.git
cd sales-commission-agent

# 2. Run the whole audit on the reviewed sample calls (well under a second)
python3 -m commission_audit 2026-10-31 --approved examples/sample-run/approved_exceptions.csv
```

You'll see:

```
PASS  plan_terms.csv matches the plan text  20 terms
PASS  Every input file loads  13 files
PASS  Every statement line ties to a deal and an AE  54 lines
PASS  Every deal ties to a customer and an AE  31 deals, 25 customers
PASS  Every first invoice ties to the invoice files  30 first invoices found; ...
PASS  Every exception request ties to a deal  10 requests
FLAG  Statements add up to the payroll register  1 unsupported payment(s)
10 of 10 exception requests have an approved call (examples/sample-run/approved_exceptions.csv)
61 payout lines, 26 with findings; 26 review-queue items
  paid_runs  paid  222,972.00  plan  193,282.00  net over  29,690.00
  draft      paid   22,260.00  plan    5,328.00  net over  16,932.00
  all        paid  245,232.00  plan  198,610.00  net over  46,622.00
wrote output/2026-10-31/
```

To make your own exception calls instead of using the saved ones:

```bash
# 3. Let Claude Code judge the managers' requests (writes output/exception_calls.csv)
claude
> /exception-review

# 4. Read the calls, edit any you disagree with, then approve them with your name
python3 -m commission_audit approve output/exception_calls.csv --by "Your Name" --note "Q3 review"

# 5. Run again; it now uses data/approved_exceptions.csv
python3 -m commission_audit 2026-10-31

# Run the tests
python3 -m unittest discover tests -v
```

---

## What the outputs look like

Each run writes six files to `output/<audit date>/`. A full set from the sample run is in [`examples/sample-run/2026-10-31/`](examples/sample-run/2026-10-31/).

| File | What it holds |
|---|---|
| `findings.csv` | One row per payout line: paid against recomputed, the difference, a flag and every plan rule behind it ("base is TCV 300,000; plan 2.1 pays on first-year ACV 150,000") |
| `rep_summary.csv` | Per AE: quota, quota credit and attainment the plan's way and as payroll paid it, accelerators, and total paid against the plan |
| `next_run_corrections.csv` | Every change the draft run needs before it's paid, one line each with the plan section it rests on. The run checks that applying them gives the recomputed total |
| `audit_memo.md` | A DRAFT memo to the VP Finance and the Compensation Committee: totals, findings by error and by AE, the corrections, the exception calls with who approved them, clawbacks and open questions. Never addressed to a rep |
| `review_queue.csv` | Every item a person must clear, largest dollar effect first |
| `tieout.md` | The run's checks, each PASS, FLAG or FAIL, then totals, clawbacks and clawback risk |

By AE, Jul 15 to Nov 15:

| AE | Q3 attainment, plan | Q3 attainment, as paid | Paid | Plan allows | Difference |
|---|---:|---:|---:|---:|---:|
| Marcus Lee | 92% | 130% | $115,720 | $84,160 | +$31,560 |
| Priya Shah | 90% | 118% | $84,000 | $74,400 | +$9,600 |
| Tom Becker | 57% | 76% | $9,412 | $6,040 | +$3,372 |
| Alex Moreno | 116% of ramp quota | 74% of full quota | $18,540 | $15,180 | +$3,360 |
| Dana Ortiz | 86% | 115% | $17,560 | $18,830 | -$1,270 |

The top of the review queue for Oct 31, 2026:

| Flag | Item | Dollar effect | Why a person looks |
|---|---|---:|---|
| MISSING_CLAWBACK | D-201 Horizon Sports Network | 16,500 | June invoice 107 days past due; the Nov 15 draft has no clawback |
| CLAWBACK_RISK | D-302 Summit Airlines Inflight | 9,600 | Disputed July invoice 77 days past due; clawed back at Nov 30 if still unpaid |
| OVERPAID | D-304 Northwind Media Partners | 6,000 | Paid on $300,000 two-year TCV, not $150,000 first-year ACV |
| OVERPAID | D-302 Summit Airlines Inflight | 5,520 | Paid on list price, and the second half before the customer paid |
| ACCELERATOR_CHANGE | Marcus Lee | 4,200 | 92% of quota once renewals, TCV and list price come out |
| OVERPAID | D-315 Horizon Sports Podcasts | 3,900 | An affiliate of an existing customer paid as a new logo, with a SPIF |
| CREDIT_MISMATCH | D-308 Lakeside Cinemas | 3,840 | Credited to Alex Moreno; the account owner is Dana Ortiz |

Plus the eight rejected exception requests, the other accelerators, the split, timing and SPIF lines, and Dana Ortiz's $750 Oct 15 register payment that no statement line supports.

---

## How it works

1. **Check the plan terms.** `plan_terms.csv` is the structured copy of the plan the code runs on. Each run looks every rate, threshold, band, SPIF term and day count up in the plan section it names. Any difference stops the run (`TERMS_MISMATCH`).
2. **Load and tie out.** Every statement line ties to a deal and an AE, every deal to a customer, every first invoice to the cash files, and the statements add up to the payroll register for every AE and run. A failed tie-out stops the run; an unsupported register amount goes to the review queue.
3. **Apply the plan's defaults.** For each deal: deal type (an affiliate is an expansion), credit (the account owner; equal shares when a split doesn't total 100%), rate (halved over 25% off list with no Deal Desk ticket), base (first-year ACV at contract price, never TCV or list), and booking date (countersignature; early renewals at their start).
4. **Judge the exception requests.** `/exception-review` has Claude Code name the plan section that decides each manager request, call it allow or reject, quote the section in a one-line reason, and rate itself high, medium or low. It never changes a deal, an amount or a date. A person approves the calls with `approve`; only approved calls change a default.
5. **Calculate.** Both payout halves and their runs from the cash files, Q3 quota credit and marginal accelerators (with the ramp quota for a new hire), SPIFs on approved claims that meet Section 6.1, and clawbacks at each month-end from AR aging.
6. **Compare and draft.** Match every recomputed line to payroll's, then write the findings, the AE summary, the corrections to the draft run, the review queue, the memo draft and the tie-out.

| Step | Python | Claude Code | Person |
|---|---|---|---|
| Plan terms | Checks them against the plan text | | Confirms once per plan year or plan change |
| Load and tie out | All of it | | Fixes a failed tie-out |
| Plan defaults | All of it | | Reviews |
| Exception requests | Applies approved calls | Proposes a call per request | Approves or changes each call |
| Commission, accelerators, clawbacks | All of it | | Reviews |
| Corrections and memo | Fills in every number | | Approves, then sends to payroll outside the agent |

See [HUMAN_IN_THE_LOOP.md](HUMAN_IN_THE_LOOP.md) for every flag and how a reviewer clears the queue.

---

## Tests

100 tests with Python's built-in `unittest`, run with `python3 -m unittest discover tests -v`. The numbered ones follow the build plan:

1. Every file loads. Every statement line ties to a deal, every deal to a customer and an AE, and every first invoice to the cash files. Statements add up to the payroll register except Dana Ortiz's Oct 15 run, which is $750 over and flagged UNSUPPORTED_PAYMENT.
2. `plan_terms.csv` matches the plan: every rate, threshold, band, SPIF term and day count. A mistyped rate stops the run.
3. Hand-checked examples you can follow on paper: D-304 on ACV not TCV, D-311 cut to 50/50, D-306 at half rate, and a marginal accelerator that crosses both bands.
4. The plan defaults on all 31 deals match the answer key: deal type, credit shares, rate, booking date and both payout runs.
5. The exception calls match the answer key 10 of 10, including all eight rejections.
6. Q3 quota credit, attainment and accelerators match for all five AEs. Only Alex Moreno earns an accelerator: $480.
7. Clawbacks at Oct 31 are D-201 $16,500, D-202 $1,440 and D-307 $432; D-302 is the only clawback risk; no collection half is paid after a clawback.
8. Every payout line matches: $222,972 paid against $193,282 in the four paid runs, and $22,260 drafted against $5,328 for Nov 15.
9. `next_run_corrections.csv` turns the Nov 15 draft into the plan's $5,328, and the memo says DRAFT with every number equal to `findings.csv`.

Plus checks that Claude can't change a deal, an amount or a date, or add or drop a request; that approvals record who approved and are logged; that an unapproved request changes nothing; that output CSVs escape spreadsheet formulas; and that the saved sample run matches a fresh one.

---

## The demo data

The cash side reuses the four files from the Days Sales Outstanding agent unchanged. The sales side is new. See [`data/README.md`](data/README.md) for every file.

| File | What it holds |
|---|---|
| `data/comp_plan_fy2026.md` | The synthetic AE plan, Sections 1 to 10 |
| `data/plan_terms.csv` | The plan's rates, thresholds and dates as rows, each with its section |
| `data/reps.csv` | Five AEs: hire date, annual quota, territory |
| `data/bookings_crm.csv` | 31 closed-won deals, June to September 2026 |
| `data/customer_master.csv`, `new_customers.csv` | Account owner of record and parent account |
| `data/payment_history.csv`, `ar_aging.csv`, `new_logo_invoices.csv`, `disputes.csv` | Paid dates, open invoices at Oct 31 and disputes |
| `data/comp_exceptions_requested.csv` | Ten requests from sales managers, some wrong on purpose |
| `data/commission_statements.csv`, `payroll_register.csv` | Every payout line payroll paid or drafted, and its totals per AE per run |
| `data/answer_key_*.csv` | The right call on each request, and the right commission per deal, AE and line |

The cash files bill each customer once a month, not per contract, so the first monthly invoice after a deal's start stands in for the contract's first invoice. `tools/make_sample_data.py` builds the sales-side data and `tools/reference_calc.py` writes the answer keys independently of the agent.

## Client docs

[`client docs/`](client%20docs/) holds consulting materials built from the sample run, each as a PDF: an executive memo to the CFO, a controls and risk memo, a board presentation, a two-page commission dashboard, a client pitch deck with a 4-week pilot, and an overview and instructions guide. The decks are also editable PowerPoint.

## Media

- [`media/Sales Commission Agent Step-by-Step Video.mp4`](media/Sales%20Commission%20Agent%20Step-by-Step%20Video.mp4) is a narrated, 2 minute 19 second, 1080p walkthrough of one audit run in seven steps, with subtitles. The screens are mock-ups of the sample data, the voice is Kokoro (Apache 2.0) and the quiet music bed was synthesized in code.
- [`media/Sales Commission Overview Video.mp4`](media/Sales%20Commission%20Overview%20Video.mp4) is a 30-second, 1080p overview of the five stages on the sample run: tie-out, recalculation under the plan, exception and clawback review, the payroll check and the audit memo. The score is original and was synthesized in code.

---

## Repo layout

```
CLAUDE.md                            agent instructions and hard rules
HUMAN_IN_THE_LOOP.md                 who decides what, the review queue, approvals
SECURITY.md                          how to report a problem, and how the agent handles data
CHANGELOG.md                         what changed
.claude/commands/exception-review.md the /exception-review judgment step
commission_audit/                    the Python package
  data.py                            load the CSVs, merge customers and invoices
  tieout.py                          statement, deal, invoice and register tie-outs
  terms.py                           plan terms and the check against the plan text
  calc.py                            the plan's defaults per deal
  review.py                          Claude's calls, the approve step, the review queue
  payout.py                          payout runs, accelerators, SPIFs, clawbacks, the comparison
  memo.py                            corrections to the draft run and the memo draft
  safe_csv.py                        escapes spreadsheet formulas in output CSVs
  __main__.py                        command line: python3 -m commission_audit
data/                                synthetic inputs and the answer keys
examples/sample-run/                 saved Claude calls, the approval, and a full run for Oct 31, 2026
client docs/                         memos, board presentation, dashboard, pitch deck and guide, as PDFs
media/                               Sales Commission Overview Video.mp4, a 30-second overview
                                     Sales Commission Agent Step-by-Step Video.mp4, a narrated walkthrough
tools/                               the scripts that built the sample data and answer keys
tests/                               unittest tests, one file per build stage
```

---

## What it does not do

- **Change payroll.** It writes a corrections file. A person sends approved changes to payroll outside the agent.
- **Contact a rep or manager.** The memo is a draft for the VP Finance and the Compensation Committee; people decide who hears what.
- **Write to the CRM or the plan.** It reads files and writes files. It has no connection to Salesforce, an ERP or a payroll system.
- **Decide on recovering pay.** It sizes overpayments and never schedules a deduction. Recovering commission is governed by wage law, which differs by state; the Compensation Committee, HR and Payroll decide, with counsel.
- **Give legal or wage-law advice.** Every plan defines ACV, splits and clawbacks in its own words. The sample plan is made up.

Later versions could read the plan straight from a PDF, handle several plans and mid-year plan changes as dated versions, pull bookings from Salesforce and cash from the ERP, and connect to the DSO agent so a rising past-due balance shows the commission it puts at risk.

---

## Disclaimer

Demo project with synthetic data. It's not legal, payroll or wage-law advice. Comp plans vary company to company; have your compensation, HR and legal teams confirm the rules before relying on anything like this for real pay. See [SECURITY.md](SECURITY.md) for how the agent handles data.

MIT License · Built by [Kamil Kolacek](https://www.linkedin.com/in/kamil-kolacek) with Claude Code.
