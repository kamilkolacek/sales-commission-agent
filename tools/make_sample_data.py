"""Build the synthetic sample data for the sales commission audit agent.

Everything here is made up for Lumina Streaming Co., a fictional company. The four files copied
from the DSO agent (customer_master, ar_aging, payment_history, disputes) are used unchanged; this
script writes the rest, including commission statements that contain planted payroll errors.

Run from the repo root:  python3 tools/make_sample_data.py
"""
import csv
import datetime as dt
import os

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
D = dt.date.fromisoformat


def write(name, header, rows):
    with open(os.path.join(DATA, name), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


# ---------------------------------------------------------------- plan terms (Section numbers match the plan)
TERMS = [
    ("rate_new_logo", "0.10", "3.1"),
    ("rate_expansion", "0.08", "3.2"),
    ("rate_renewal", "0.02", "3.3"),
    ("discount_threshold", "0.25", "3.4"),
    ("discount_rate_factor", "0.50", "3.4"),
    ("ramp_quota_factor", "0.50", "7.2"),
    ("accel_band1_floor", "1.00", "7.3"),
    ("accel_band1_extra", "0.02", "7.3"),
    ("accel_band2_floor", "1.25", "7.3"),
    ("accel_band2_extra", "0.04", "7.3"),
    ("early_renewal_days", "90", "5.2"),
    ("spif_amount", "1500", "6.1"),
    ("spif_min_acv", "50000", "6.1"),
    ("spif_product", "Ad-supported tier", "6.1"),
    ("spif_start", "2026-07-01", "6.1"),
    ("spif_end", "2026-09-30", "6.1"),
    ("booking_payout_share", "0.50", "8.2"),
    ("run_day", "15", "8.1"),
    ("clawback_days_past_due", "90", "9.1"),
    ("cancel_clawback_days", "90", "9.2"),
]

# ---------------------------------------------------------------- sales roster
REPS = [
    # rep_id, name, role, hire_date, termination_date, annual_quota_acv, territory
    ("R-01", "Priya Shah", "Enterprise AE", "2022-03-01", "", 2400000, "Enterprise West"),
    ("R-02", "Marcus Lee", "Enterprise AE", "2021-06-14", "", 2400000, "Enterprise East"),
    ("R-03", "Dana Ortiz", "Mid-Market AE", "2023-01-09", "", 1200000, "Mid-Market"),
    ("R-04", "Tom Becker", "SMB AE", "2024-02-05", "", 600000, "SMB"),
    ("R-05", "Alex Moreno", "Mid-Market AE", "2026-07-01", "", 1200000, "Mid-Market"),
]

# ---------------------------------------------------------------- new logos (not in the DSO customer master)
NEW_CUSTOMERS = [
    # same columns as customer_master.csv, plus parent_customer_id
    ("C-1021", "Harborview Stadium Group", "Mid-Market", 100000, 30, "Alex Moreno", "harborview-stadium-group", ""),
    ("C-1022", "Horizon Sports Podcasts LLC", "Enterprise", 150000, 30, "Marcus Lee", "horizon-sports-podcasts", "C-1018"),
    ("C-1023", "Tidewater Hotels", "Mid-Market", 60000, 30, "Dana Ortiz", "tidewater-hotels", ""),
    ("C-1024", "Mesa Fitness Collective", "SMB", 30000, 30, "Tom Becker", "mesa-fitness-collective", ""),
    ("C-1025", "Alder Creek Schools", "Mid-Market", 90000, 30, "Alex Moreno", "alder-creek-schools", ""),
]

# First invoices for the new logos (same columns as payment_history.csv; blank paid = still open at Oct 31)
NEW_LOGO_INVOICES = [
    ("C-1021", "INV-1021-202609", "2026-09-01", "2026-10-01", "7500.00", "2026-10-03", "7500.00"),
    ("C-1022", "INV-1022-202609", "2026-09-01", "2026-10-01", "10000.00", "2026-09-29", "10000.00"),
    ("C-1023", "INV-1023-202610", "2026-10-01", "2026-10-31", "4583.33", "", ""),
    ("C-1024", "INV-1024-202608", "2026-08-01", "2026-08-31", "2500.00", "2026-08-28", "2500.00"),
    ("C-1025", "INV-1025-202610", "2026-10-01", "2026-10-31", "7000.00", "", ""),
]

# ---------------------------------------------------------------- CRM closed-won deals
# deal_id, customer_id, crm_deal_type, product, rep_id, rep_pct, split_rep_id, split_pct,
# close_date, signature_date, start_date, term_months, list_acv, acv, deal_desk_ticket, first_invoice_id
DEALS = [
    # June deals: booking half already paid in the Jul 15 run; in scope for payout and clawback checks
    ("D-201", "C-1018", "Renewal", "Sports add-on", "R-02", 100, "", 0, "2026-06-10", "2026-06-10", "2026-06-01", 12, 1650000, 1650000, "", "INV-1018-202606"),
    ("D-202", "C-1005", "Expansion", "Ad-free tier", "R-04", 100, "", 0, "2026-06-16", "2026-06-16", "2026-06-01", 12, 36000, 36000, "", "INV-1005-202606"),
    ("D-203", "C-1011", "Renewal", "Ad-supported tier", "R-02", 100, "", 0, "2026-06-24", "2026-06-24", "2026-06-15", 12, 2000000, 2000000, "", "INV-1011-202606"),
    ("D-204", "C-1001", "Renewal", "Ad-supported tier", "R-01", 100, "", 0, "2026-06-18", "2026-06-18", "2026-07-01", 12, 1500000, 1500000, "", "INV-1001-202607"),
    ("D-205", "C-1015", "Expansion", "Ad-free tier", "R-01", 100, "", 0, "2026-06-05", "2026-06-05", "2026-06-12", 12, 130000, 120000, "", "INV-1015-202606"),
    ("D-206", "C-1020", "Expansion", "Ad-supported tier", "R-03", 100, "", 0, "2026-06-02", "2026-06-02", "2026-06-09", 12, 60000, 60000, "", "INV-1020-202606"),
    ("D-207", "C-1019", "Expansion", "Ad-free tier", "R-04", 100, "", 0, "2026-06-10", "2026-06-10", "2026-06-14", 12, 12000, 12000, "", "INV-1019-202606"),
    # Q3 deals
    ("D-301", "C-1001", "Expansion", "Ad-supported tier", "R-01", 100, "", 0, "2026-07-08", "2026-07-08", "2026-08-01", 12, 260000, 240000, "", "INV-1001-202608"),
    ("D-302", "C-1006", "Expansion", "Ad-free tier", "R-02", 100, "", 0, "2026-07-14", "2026-07-14", "2026-07-15", 12, 120000, 102000, "", "INV-1006-202607"),
    ("D-303", "C-1002", "Renewal", "Ad-free tier", "R-02", 100, "", 0, "2026-08-20", "2026-08-20", "2026-09-01", 12, 120000, 120000, "", "INV-1002-202609"),
    ("D-304", "C-1003", "Expansion", "Sports add-on", "R-01", 100, "", 0, "2026-09-10", "2026-09-10", "2026-10-01", 24, 160000, 150000, "", "INV-1003-202610"),
    ("D-305", "C-1004", "Expansion", "Ad-supported tier", "R-03", 100, "", 0, "2026-07-22", "2026-07-22", "2026-08-01", 12, 100000, 96000, "", "INV-1004-202608"),
    ("D-306", "C-1008", "Expansion", "Education subscription", "R-03", 100, "", 0, "2026-08-05", "2026-08-05", "2026-09-01", 12, 90000, 60000, "", "INV-1008-202609"),
    ("D-307", "C-1013", "Expansion", "Ad-free tier", "R-04", 100, "", 0, "2026-07-03", "2026-07-03", "2026-07-01", 12, 10800, 10800, "", "INV-1013-202607"),
    ("D-308", "C-1012", "Expansion", "Ad-supported tier", "R-05", 100, "", 0, "2026-08-18", "2026-08-18", "2026-08-15", 12, 50000, 48000, "", "INV-1012-202608"),
    ("D-309", "C-1016", "Expansion", "Ad-supported tier", "R-02", 100, "", 0, "2026-09-30", "2026-10-02", "2026-10-15", 12, 80000, 72000, "", "INV-1016-202610"),
    ("D-310", "C-1020", "Renewal", "Ad-supported tier", "R-03", 100, "", 0, "2026-09-15", "2026-09-15", "2026-10-01", 12, 90000, 90000, "", "INV-1020-202610"),
    ("D-311", "C-1009", "Expansion", "Sports add-on", "R-01", 60, "R-02", 60, "2026-08-27", "2026-08-27", "2026-09-01", 12, 190000, 180000, "", "INV-1009-202609"),
    ("D-312", "C-1015", "Expansion", "Ad-free tier", "R-01", 100, "", 0, "2026-09-22", "2026-09-22", "2026-10-01", 12, 60000, 60000, "", "INV-1015-202610"),
    ("D-313", "C-1014", "Expansion", "Ad-free tier", "R-04", 100, "", 0, "2026-07-10", "2026-07-10", "2026-08-01", 12, 12000, 12000, "", "INV-1014-202608"),
    ("D-314", "C-1021", "New logo", "Ad-supported tier", "R-05", 100, "", 0, "2026-08-12", "2026-08-12", "2026-09-01", 12, 95000, 90000, "", "INV-1021-202609"),
    ("D-315", "C-1022", "New logo", "Ad-supported tier", "R-02", 100, "", 0, "2026-08-24", "2026-08-24", "2026-09-01", 12, 125000, 120000, "", "INV-1022-202609"),
    ("D-316", "C-1023", "New logo", "Ad-supported tier", "R-03", 100, "", 0, "2026-09-08", "2026-09-08", "2026-10-01", 12, 60000, 55000, "", "INV-1023-202610"),
    ("D-317", "C-1024", "New logo", "Ad-supported tier", "R-04", 100, "", 0, "2026-07-28", "2026-07-28", "2026-08-01", 12, 30000, 30000, "", "INV-1024-202608"),
    ("D-318", "C-1025", "New logo", "Education subscription", "R-05", 100, "", 0, "2026-09-18", "2026-09-18", "2026-10-01", 12, 90000, 84000, "", "INV-1025-202610"),
    ("D-319", "C-1017", "Renewal", "Ad-free tier", "R-03", 100, "", 0, "2026-08-30", "2026-08-30", "2027-01-01", 12, 45000, 45000, "", ""),
    ("D-320", "C-1007", "Expansion", "Sports add-on", "R-04", 100, "", 0, "2026-08-11", "2026-08-11", "2026-09-01", 12, 18000, 18000, "", "INV-1007-202609"),
    ("D-321", "C-1019", "Renewal", "Ad-free tier", "R-04", 100, "", 0, "2026-09-03", "2026-09-03", "2026-10-01", 12, 28000, 28000, "", "INV-1019-202610"),
    ("D-322", "C-1010", "Expansion", "Ad-supported tier", "R-04", 100, "", 0, "2026-09-14", "2026-09-14", "2026-10-01", 12, 16000, 15000, "", "INV-1010-202610"),
    ("D-324", "C-1016", "Expansion", "Ad-free tier", "R-02", 100, "", 0, "2026-07-20", "2026-07-20", "2026-08-01", 12, 60000, 60000, "", "INV-1016-202608"),
    ("D-323", "C-1011", "Expansion", "Sports add-on", "R-02", 100, "", 0, "2026-07-29", "2026-07-29", "2026-08-01", 12, 200000, 180000, "DD-4471", "INV-1011-202608"),
]

# ---------------------------------------------------------------- exception requests from sales managers
# Some are wrong on purpose. The right call on each is in answer_key_exceptions.csv.
EXCEPTIONS = [
    ("EX-01", "D-308", "CREDIT_REASSIGN", "Credit Alex Moreno 100%", "Kim Park (Mid-Market manager)", "2026-09-02",
     "Alex ran every call on the Lakeside expansion while Dana was on leave. Please credit Alex."),
    ("EX-02", "D-315", "DEAL_TYPE", "Treat as New logo and pay the Q3 SPIF", "Jordan Hale (Enterprise manager)", "2026-09-04",
     "Horizon Sports Podcasts LLC is a separate legal entity with its own contract and its own AP team."),
    ("EX-03", "D-311", "SPLIT", "Keep the 60/60 split", "Jordan Hale (Enterprise manager)", "2026-09-04",
     "Priya and Marcus both did the full work on Blue Fjord. Each should get 60%."),
    ("EX-04", "D-306", "DISCOUNT_APPROVAL", "Pay full rate on the 33% discount", "Kim Park (Mid-Market manager)", "2026-08-20",
     "Deal Desk agreed to the discount on a call before signing. The ticket was never opened."),
    ("EX-05", "D-309", "BOOKING_DATE", "Book in Q3 on the Sep 30 close date", "Jordan Hale (Enterprise manager)", "2026-10-05",
     "Vantage agreed to terms on Sep 30. Their legal team countersigned on Oct 2."),
    ("EX-06", "D-316", "SPIF_CLAIM", "Pay the Q3 SPIF", "Kim Park (Mid-Market manager)", "2026-10-02",
     "New logo, Ad-supported tier, $55,000 ACV, countersigned Sep 8."),
    ("EX-07", "D-314", "SPIF_CLAIM", "Pay the Q3 SPIF", "Kim Park (Mid-Market manager)", "2026-10-02",
     "New logo, Ad-supported tier, $90,000 ACV, countersigned Aug 12."),
    ("EX-08", "D-317", "SPIF_CLAIM", "Pay the Q3 SPIF", "Sam Rivera (SMB manager)", "2026-10-02",
     "Mesa is $30,000 now, but the Q4 add-on we are negotiating takes it over $50,000."),
    ("EX-09", "D-202", "CLAWBACK_WAIVER", "Waive the clawback", "Sam Rivera (SMB manager)", "2026-11-03",
     "Polaris says payment for the June invoice goes out next week. Please do not claw back Tom's commission."),
    ("EX-10", "D-319", "EARLY_RENEWAL", "Pay now on the Aug 30 signature", "Kim Park (Mid-Market manager)", "2026-09-01",
     "Pinecrest renewed early. Dana closed it in August and should be paid in September."),
]


# ---------------------------------------------------------------- payroll's commission statements (with planted errors)
def next_run(d):
    """The 15th of the month after date d."""
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return dt.date(y, m, 15)


def build_statements():
    """What the payroll team actually paid, Jul 15 to Oct 15, plus the Nov 15 run as drafted.

    Planted errors (the agent should find each one):
      1. D-304: commission base is TCV, not first-year ACV.
      2. D-302: commission base is the billed list price, not the contract price.
      3. D-302: collection half paid in the Sep 15 run though the invoice is unpaid and disputed.
      4. Renewals counted toward quota attainment (inflates accelerators).
      5. D-306: full rate paid on a 33% discount with no Deal Desk ticket.
      6. D-311: CRM split of 60/60 paid as is.
      7. D-309: booked on the CRM close date (Sep 30), not the Oct 2 countersignature.
      8. SPIF paid on every claim, including D-315 (affiliate) and D-317 (under $50,000).
      9. D-315: paid at the new logo rate though the customer is an affiliate of an existing one.
     10. D-308: credited to Alex Moreno, not Dana Ortiz, the account owner.
     11. D-319: early renewal paid on signature instead of in the quarter of its start date.
     12. Alex Moreno's Q3 quota taken at the full $300,000, not the $150,000 ramp quota.
     13. The Nov 15 draft has no clawbacks (D-201, D-202, D-307 are 90+ days past due at Oct 31).
    Plus a $750 manual adjustment in the payroll register with no statement line behind it.
    """
    rates = {"New logo": 0.10, "Expansion": 0.08, "Renewal": 0.02}
    paid = {}
    with open(os.path.join(DATA, "payment_history.csv")) as f:
        for r in csv.DictReader(f):
            paid[r["invoice_id"]] = r["paid_date"]
    for r in NEW_LOGO_INVOICES:
        if r[5]:
            paid[r[1]] = r[5]

    quota = {"R-01": 600000, "R-02": 600000, "R-03": 300000, "R-04": 150000, "R-05": 300000}  # error 12
    lines = []
    credit = {k: 0.0 for k in quota}
    for (did, cid, dtype, product, rep, rpct, srep, spct, close, sig, start, term,
         list_acv, acv, ticket, inv) in DEALS:
        base = acv
        if did == "D-304":
            base = acv * term / 12          # error 1: TCV
        if did == "D-302":
            base = list_acv                 # error 2: billed at list
        rate = rates[dtype]                 # errors 5 and 9: no discount rule, CRM deal type
        shares = [(rep, rpct / 100)] + ([(srep, spct / 100)] if srep else [])   # error 6
        book_run = next_run(D(close))       # error 7: CRM close date; error 11: no early renewal rule
        coll_run = next_run(D(paid[inv])) if inv in paid else None
        if did == "D-302":
            coll_run = dt.date(2026, 9, 15)  # error 3
        q3 = dt.date(2026, 7, 1) <= D(close) <= dt.date(2026, 9, 30)
        for r_id, share in shares:
            amt = round(base * rate * share * 0.5, 2)
            for run, kind in ((book_run, "BOOKING_50"), (coll_run, "COLLECTION_50")):
                if run and dt.date(2026, 7, 15) <= run <= dt.date(2026, 11, 15):
                    lines.append([run, r_id, did, kind, round(base * share, 2), rate, amt])
            if q3:
                credit[r_id] += base * share  # error 4: renewals counted too
    # accelerators, Oct 15 run
    for r_id, q in quota.items():
        c = credit[r_id]
        b1 = max(0, min(c, 1.25 * q) - q)
        b2 = max(0, c - 1.25 * q)
        amt = round(b1 * 0.02 + b2 * 0.04, 2)
        if amt:
            lines.append([dt.date(2026, 10, 15), r_id, "", "ACCELERATOR", round(b1 + b2, 2), "", amt])
    # SPIFs, Oct 15 run: every claim paid (error 8), plus D-315 via EX-02
    owner = {d[0]: d[4] for d in DEALS}
    for did in ("D-314", "D-315", "D-316", "D-317"):
        lines.append([dt.date(2026, 10, 15), owner[did], did, "SPIF", "", "", 1500.00])
    lines.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    out = []
    for i, (run, r_id, did, kind, credited, rate, amt) in enumerate(lines, 1):
        status = "draft" if run == dt.date(2026, 11, 15) else "paid"
        out.append([f"L-{i:03d}", run.isoformat(), status, r_id, did, kind,
                    f"{credited:.2f}" if credited != "" else "", rate, f"{amt:.2f}"])
    return out


def build_register(statements):
    """Payroll register: one total per rep per run, as payroll sent it to the bank."""
    tot = {}
    for line in statements:
        key = (line[1], line[3])
        tot[key] = tot.get(key, 0.0) + float(line[8])
    tot[("2026-10-15", "R-03")] = tot.get(("2026-10-15", "R-03"), 0.0) + 750.00  # unsupported manual adjustment
    rows = []
    for (run, rep), amt in sorted(tot.items()):
        status = "draft" if run == "2026-11-15" else "paid"
        note = "includes manual adjustment 750.00 per email" if (run, rep) == ("2026-10-15", "R-03") else ""
        rows.append([run, status, rep, f"{amt:.2f}", note])
    return rows


def main():
    write("plan_terms.csv", ["term", "value", "plan_section"], TERMS)
    write("reps.csv", ["rep_id", "rep_name", "role", "hire_date", "termination_date", "annual_quota_acv", "territory"], REPS)
    write("new_customers.csv",
          ["customer_id", "customer_name", "segment", "credit_limit", "payment_terms_days", "account_owner",
           "account_owner_email", "ar_contact_email", "currency", "parent_customer_id"],
          [(c, n, s, cl, t, o, o.lower().replace(" ", ".") + "@luminastreaming.example", f"ap@{slug}.example", "USD", p)
           for c, n, s, cl, t, o, slug, p in NEW_CUSTOMERS])
    write("new_logo_invoices.csv",
          ["customer_id", "invoice_id", "invoice_date", "due_date", "invoice_amount", "paid_date", "paid_amount"],
          NEW_LOGO_INVOICES)
    write("bookings_crm.csv",
          ["deal_id", "customer_id", "deal_type", "product", "rep_id", "rep_split_pct", "split_rep_id", "split_rep_pct",
           "close_date", "signature_date", "start_date", "term_months", "list_acv", "acv", "tcv", "discount_pct",
           "deal_desk_ticket", "first_invoice_id"],
          [(d[0], d[1], d[2], d[3], d[4], d[5], d[6], d[7] or "", d[8], d[9], d[10], d[11],
            f"{d[12]:.2f}", f"{d[13]:.2f}", f"{d[13] * d[11] / 12:.2f}", f"{1 - d[13] / d[12]:.4f}", d[14], d[15])
           for d in DEALS])
    write("comp_exceptions_requested.csv",
          ["request_id", "deal_id", "request_type", "requested_treatment", "requested_by", "requested_date", "reason_given"],
          EXCEPTIONS)
    st = build_statements()
    write("commission_statements.csv",
          ["line_id", "run_date", "status", "rep_id", "deal_id", "line_type", "credited_acv", "rate", "amount"], st)
    write("payroll_register.csv", ["run_date", "status", "rep_id", "total_paid", "note"], build_register(st))
    print(f"wrote sample data: {len(DEALS)} deals, {len(st)} statement lines")


if __name__ == "__main__":
    main()
