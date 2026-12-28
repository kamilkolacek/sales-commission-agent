# Sample data: sales commission audit agent

All data is synthetic, for the fictional Lumina Streaming Co. No real company, customer, rep or
pay data. The audit covers the commission runs paid Jul 15, Aug 15, Sep 15 and Oct 15, 2026, and
the Nov 15, 2026 run as payroll drafted it. Bookings are June to September 2026 (June deals only
for payout and clawback checks; Q2 quota and accelerators were settled earlier and are out of scope).

## Reused unchanged from the DSO agent (the cash side)

| File | Used for |
|---|---|
| `customer_master.csv` | Account owner of record for crediting (plan 4.2) |
| `payment_history.csv` | Paid dates that release the collection half (8.3) |
| `ar_aging.csv` | Open invoices at Oct 31 for clawbacks (9.1) and clawback risk |
| `disputes.csv` | Why an invoice is unpaid (DSP-001 is the list-price dispute behind D-302) |

These files bill each customer once a month and are not split by contract, so for an existing
customer the first monthly invoice on or after a deal's start stands in for "the first invoice
under the contract". 25 of the 31 deals tie to a customer and an invoice in these files.

## New for this agent (the sales side)

| File | What it holds |
|---|---|
| `comp_plan_fy2026.md` | The synthetic FY2026 AE compensation plan, Sections 1 to 10 |
| `plan_terms.csv` | The plan's rates, thresholds and dates as rows, each with its section |
| `reps.csv` | Five AEs: hire date, annual quota, territory |
| `bookings_crm.csv` | 31 closed-won deals: type, product, rep and split, close and countersignature dates, start, term, list ACV, ACV, TCV, discount, Deal Desk ticket, first invoice |
| `new_customers.csv` | Five new logos, same columns as the customer master plus `parent_customer_id` |
| `new_logo_invoices.csv` | First invoices for the new logos, same columns as `payment_history.csv` (blank paid date = open) |
| `comp_exceptions_requested.csv` | Ten exception requests from sales managers, some wrong on purpose |
| `commission_statements.csv` | Every payout line payroll paid or drafted, with planted errors |
| `payroll_register.csv` | Payroll's total per rep per run, as sent to the bank |

## Answer keys (for scoring only)

| File | What it holds |
|---|---|
| `answer_key_exceptions.csv` | The right call on each request and the plan section it rests on |
| `answer_key_deals.csv` | Each deal's right type, credit share, rate, commission and payout runs |
| `answer_key_reps.csv` | Q3 quota, quota credit, attainment and accelerator per rep; paid vs right |
| `answer_key_lines.csv` | Every payout line, paid vs right, with the plan rules behind each difference |

`tools/make_sample_data.py` writes the sales-side files and the statements. `tools/reference_calc.py`
writes the deal, rep and line answer keys from the data files alone, using
`answer_key_exceptions.csv` as the approved calls.
