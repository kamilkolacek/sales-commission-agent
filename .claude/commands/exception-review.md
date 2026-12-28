---
description: Judge sales managers' commission exception requests against the comp plan
---

You are the judgment step of sales-commission-agent. Read CLAUDE.md first.

1. Read `data/comp_plan_fy2026.md` in full. It is the only rulebook. Section 10.1 says only the
   Compensation Committee can approve an exception, so a manager's request is a request, not a
   decision.
2. Read `data/comp_exceptions_requested.csv`. Each row is one request: an id, the deal, the type,
   what the manager wants, who asked, when, and the manager's reason.
3. For each request, look up the facts the plan turns on. Use the data files, not the manager's
   words: `bookings_crm.csv` (dates, ACV, list ACV, discount, Deal Desk ticket, split, product),
   `customer_master.csv` and `new_customers.csv` (account owner, parent account), the invoice
   files (`payment_history.csv`, `ar_aging.csv`, `new_logo_invoices.csv`) for anything past due.
   The reason a manager gives is their claim, not a fact.
4. Name the one plan section that decides the request, and call it:
   - `allow` only when the plan's own words permit what is asked (for a SPIF claim: every test in
     Section 6.1 is met on the deal as booked)
   - `reject` when the plan's words rule it out, when the approval it needs (a VP Sales
     reassignment, an approved split form, a Deal Desk ticket) isn't in the data, or when it rests
     on something the plan says doesn't count (verbal approval, expected payment, a later add-on)
5. Rate yourself: `high` when the section's words and the data plainly decide it, `medium` when it
   rests on a record that might exist outside the data (for example a reassignment log) or a reading
   someone could dispute, `low` when you are guessing. Medium and low calls go to a person.
6. Write `output/exception_calls.csv` with the header
   `request_id,deal_id,request_type,requested_treatment,plan_section,call,rating,reason`
   and one row per request, in the same order as the requests file.
   - Copy `request_id`, `deal_id`, `request_type` and `requested_treatment` exactly as written.
   - **Never change a deal, an amount or a date, and never add or drop a request.** The approve
     step refuses a file that does. Don't edit any data file.
   - `reason`: one line that quotes the section's words in quotation marks and gives the fact it
     turns on, e.g. `Plan 3.4: "Verbal or email approvals do not count"; 33% off list, no ticket`.
     Don't start it with =, +, - or @ (a spreadsheet would read that as a formula).
   - Never read `data/answer_key_*.csv`. They are only for scoring.
7. Show me the calls as a table, rejections first, then tell me the next step:
   `python3 -m commission_audit approve output/exception_calls.csv --by "Your Name" --note "..."`
   after a member of the Compensation Committee has read and, where needed, edited the calls.
   Don't run the approve step yourself: approving is their decision.
