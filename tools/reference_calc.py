"""Independent reference calculation for the commission audit answer keys.

Reads only the files in data/ (never make_sample_data.py) and applies the plan as written, with
the exception calls in answer_key_exceptions.csv standing in for approved calls. Writes:
  answer_key_deals.csv   the right commission on each deal and each rep's share
  answer_key_reps.csv    Q3 quota, quota credit, attainment and accelerator per rep, paid vs right
  answer_key_lines.csv   every payout line, paid vs right, Jul 15 to Nov 15 (draft), with a finding code

Run from the repo root:  python3 tools/reference_calc.py
"""
import csv
import datetime as dt
import os
from collections import defaultdict

DATA = os.environ.get("COMMISSION_DATA") or os.path.join(os.path.dirname(__file__), "..", "data")
D = dt.date.fromisoformat
Q3 = (dt.date(2026, 7, 1), dt.date(2026, 9, 30))
FIRST_RUN, LAST_RUN = dt.date(2026, 7, 15), dt.date(2026, 11, 15)
MONTH_ENDS = [dt.date(2026, 6, 30), dt.date(2026, 7, 31), dt.date(2026, 8, 31),
              dt.date(2026, 9, 30), dt.date(2026, 10, 31)]


def rows(name):
    with open(os.path.join(DATA, name)) as f:
        return list(csv.DictReader(f))


def next_run(d):
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return dt.date(y, m, 15)


def money(x):
    return round(x + 1e-9, 2)


def main():
    t = {r["term"]: r["value"] for r in rows("plan_terms.csv")}
    rate = {"New logo": float(t["rate_new_logo"]), "Expansion": float(t["rate_expansion"]),
            "Renewal": float(t["rate_renewal"])}
    reps = {r["rep_id"]: r for r in rows("reps.csv")}
    rep_by_name = {r["rep_name"]: k for k, r in reps.items()}
    cust = {r["customer_id"]: r for r in rows("customer_master.csv")}
    cust.update({r["customer_id"]: r for r in rows("new_customers.csv")})
    calls = {r["deal_id"]: r for r in rows("answer_key_exceptions.csv")}
    req = {r["request_id"]: r for r in rows("comp_exceptions_requested.csv")}

    def allowed(deal_id, kind):
        c = calls.get(deal_id)
        return bool(c and c["call"] == "allow" and req[c["request_id"]]["request_type"] == kind)

    # invoices: id -> (customer, invoice_date, due_date, paid_date or None)
    inv = {}
    for r in rows("payment_history.csv"):
        inv[r["invoice_id"]] = (r["customer_id"], D(r["invoice_date"]), D(r["due_date"]), D(r["paid_date"]))
    for r in rows("ar_aging.csv"):
        inv[r["invoice_id"]] = (r["customer_id"], D(r["invoice_date"]), D(r["due_date"]), None)
    for r in rows("new_logo_invoices.csv"):
        inv[r["invoice_id"]] = (r["customer_id"], D(r["invoice_date"]), D(r["due_date"]),
                                D(r["paid_date"]) if r["paid_date"] else None)

    deals, lines, notes = [], [], defaultdict(list)
    credit = defaultdict(float)
    bk = {d["deal_id"]: d for d in rows("bookings_crm.csv")}
    for d in bk.values():
        did, acv = d["deal_id"], float(d["acv"])
        # deal type (2.3, 2.4)
        dtype = d["deal_type"]
        if dtype == "New logo" and cust[d["customer_id"]].get("parent_customer_id") and not allowed(did, "DEAL_TYPE"):
            dtype = "Expansion"
            notes[did].append("DEAL_TYPE")
        # crediting (4.2, 4.3)
        owner = rep_by_name[cust[d["customer_id"]]["account_owner"]]
        if d["split_rep_id"]:
            named = [d["rep_id"], d["split_rep_id"]]
            pcts = [float(d["rep_split_pct"]), float(d["split_rep_pct"])]
            if abs(sum(pcts) - 100) > 1e-9 and not allowed(did, "SPLIT"):
                shares = [(r, 1 / len(named)) for r in named]
                notes[did].append("SPLIT")
            else:
                shares = [(r, p / 100) for r, p in zip(named, pcts)]
        elif d["rep_id"] != owner and not allowed(did, "CREDIT_REASSIGN"):
            shares = [(owner, 1.0)]
            notes[did].append("CREDIT")
        else:
            shares = [(d["rep_id"], 1.0)]
        # rate (3.x)
        r = rate[dtype]
        if float(d["discount_pct"]) > float(t["discount_threshold"]) + 1e-9 and not d["deal_desk_ticket"] \
                and not allowed(did, "DISCOUNT_APPROVAL"):
            r *= float(t["discount_rate_factor"])
            notes[did].append("DISCOUNT")
        # booking date (2.5, 5.2)
        book = D(d["signature_date"])
        if allowed(did, "BOOKING_DATE"):
            book = D(d["close_date"])
        elif d["signature_date"] != d["close_date"]:
            notes[did].append("CUTOFF")
        start = D(d["start_date"])
        if dtype == "Renewal" and (start - book).days > int(t["early_renewal_days"]) and not allowed(did, "EARLY_RENEWAL"):
            book = start
            notes[did].append("EARLY_RENEWAL")
        book_run = next_run(book)
        first = d["first_invoice_id"]
        coll_run = None
        if first and inv[first][3]:
            coll_run = max(book_run, next_run(inv[first][3]))
        comm_total = acv * r
        half = float(t["booking_payout_share"])
        for rep, share in shares:
            deals.append([did, rep, dtype, f"{share:.4f}", f"{acv * share:.2f}", f"{r:.4f}",
                          f"{money(comm_total * share):.2f}", book.isoformat(), book_run.isoformat(),
                          coll_run.isoformat() if coll_run else "", "|".join(notes[did])])
            for run, kind in ((book_run, "BOOKING_50"), (coll_run, "COLLECTION_50")):
                if run and FIRST_RUN <= run <= LAST_RUN:
                    lines.append((run, rep, did, kind, money(comm_total * share * half)))
            if dtype in ("New logo", "Expansion") and Q3[0] <= book <= Q3[1]:
                credit[rep] += acv * share
        d["_book"], d["_type"], d["_first"] = book, dtype, first

    # clawbacks (9.1): any invoice under the contract 90+ days past due at a month-end
    by_cust = defaultdict(list)
    for i, (c, idate, due, pdate) in inv.items():
        by_cust[c].append((i, idate, due, pdate))
    clawed = set()
    risk = []
    for me in MONTH_ENDS:
        run = next_run(me)
        for d in bk.values():
            did = d["deal_id"]
            if did in clawed or not d["first_invoice_id"]:
                continue
            anchor = inv[d["first_invoice_id"]][1]
            under = [x for x in by_cust[d["customer_id"]] if x[1] >= anchor]
            open_at = [x for x in under if x[1] <= me and (x[3] is None or x[3] > me)]
            worst = max(((me - x[2]).days for x in open_at), default=0)
            paid_so_far = defaultdict(float)
            for (lr, rep, ldid, kind, amt) in lines:
                if ldid == did and lr <= me:
                    paid_so_far[rep] += amt
            if worst >= int(t["clawback_days_past_due"]) and paid_so_far:
                if allowed(did, "CLAWBACK_WAIVER"):
                    continue
                clawed.add(did)
                for rep, amt in paid_so_far.items():
                    if FIRST_RUN <= run <= LAST_RUN:
                        lines.append((run, rep, did, "CLAWBACK", money(-amt)))
                # collection halves after a clawback are held
                lines[:] = [x for x in lines if not (x[2] == did and x[3] == "COLLECTION_50" and x[0] > run)]
            elif me == MONTH_ENDS[-1] and 60 <= worst < 90:
                risk.append((did, worst))

    # accelerators (7.x), paid in the Oct 15 run
    reps_out = []
    accel = {}
    for rid, rp in reps.items():
        q = float(rp["annual_quota_acv"]) / 4
        hire = D(rp["hire_date"])
        if hire > Q3[0]:
            q = 0.0
        elif hire > dt.date(2026, 4, 1):          # first full quarter is Q3
            q *= float(t["ramp_quota_factor"])
        c = credit[rid]
        if q:
            f1, f2 = float(t["accel_band1_floor"]) * q, float(t["accel_band2_floor"]) * q
            b1, b2 = max(0, min(c, f2) - f1), max(0, c - f2)
            a = money(b1 * float(t["accel_band1_extra"]) + b2 * float(t["accel_band2_extra"]))
        else:
            a = 0.0
        accel[rid] = a
        if a:
            lines.append((dt.date(2026, 10, 15), rid, "", "ACCELERATOR", a))
        reps_out.append([rid, rp["rep_name"], f"{q:.2f}", f"{c:.2f}", f"{(c / q if q else 0):.4f}", f"{a:.2f}"])

    # SPIF (6.x): allowed claims that also meet 6.1
    for c in calls.values():
        if c["call"] != "allow" or req[c["request_id"]]["request_type"] != "SPIF_CLAIM":
            continue
        d = bk[c["deal_id"]]
        ok = (d["_type"] == "New logo" and d["product"] == t["spif_product"]
              and float(d["acv"]) >= float(t["spif_min_acv"]) and D(t["spif_start"]) <= d["_book"] <= D(t["spif_end"]))
        if ok:
            owner = [x for x in deals if x[0] == d["deal_id"]][0][1]
            lines.append((dt.date(2026, 10, 15), owner, d["deal_id"], "SPIF", float(t["spif_amount"])))

    # compare with what payroll paid
    paid = defaultdict(float)
    for s in rows("commission_statements.csv"):
        paid[(D(s["run_date"]), s["rep_id"], s["deal_id"], s["line_type"])] += float(s["amount"])
    right = defaultdict(float)
    for (run, rep, did, kind, amt) in lines:
        right[(run, rep, did, kind)] += amt
    out = []
    for k in sorted(set(paid) | set(right), key=lambda k: (k[0], k[1], k[2], k[3])):
        p, r = money(paid.get(k, 0.0)), money(right.get(k, 0.0))
        diff = money(p - r)
        out.append([k[0].isoformat(), "draft" if k[0] == LAST_RUN else "paid", k[1], k[2], k[3],
                    f"{p:.2f}", f"{r:.2f}", f"{diff:.2f}", "|".join(notes.get(k[2], [])) if diff else ""])

    with open(os.path.join(DATA, "answer_key_deals.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["deal_id", "rep_id", "deal_type", "share", "credited_acv", "rate", "commission",
                    "booking_date", "booking_half_run", "collection_half_run", "plan_rules_applied"])
        w.writerows(deals)
    with open(os.path.join(DATA, "answer_key_lines.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["run_date", "status", "rep_id", "deal_id", "line_type", "paid", "right", "difference", "rules"])
        w.writerows(out)
    paid_rep, right_rep = defaultdict(float), defaultdict(float)
    for row in out:
        paid_rep[row[2]] += float(row[5])
        right_rep[row[2]] += float(row[6])
    with open(os.path.join(DATA, "answer_key_reps.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["rep_id", "rep_name", "q3_quota", "q3_quota_credit", "attainment", "q3_accelerator",
                    "paid_jul15_to_nov15", "right_jul15_to_nov15", "difference"])
        for r in reps_out:
            rid = r[0]
            w.writerow(r + [f"{paid_rep[rid]:.2f}", f"{right_rep[rid]:.2f}", f"{paid_rep[rid] - right_rep[rid]:.2f}"])

    tp, tr = sum(paid_rep.values()), sum(right_rep.values())
    over = sum(float(x[7]) for x in out if float(x[7]) > 0)
    under = -sum(float(x[7]) for x in out if float(x[7]) < 0)
    print(f"paid {tp:,.2f}  right {tr:,.2f}  net over {tp - tr:,.2f}  (over {over:,.2f}, under {under:,.2f})")
    print("clawback risk at Oct 31:", risk)


if __name__ == "__main__":
    main()
