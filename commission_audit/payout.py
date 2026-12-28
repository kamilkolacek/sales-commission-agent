"""Stage 4: every payout line the plan allows, and how payroll's lines compare.

Starting from calc.py's credit lines, this builds the lines the plan pays in
each commission run of the audit window:

    BOOKING_50     half the commission, the run after the booking month (8.2)
    COLLECTION_50  the other half, the run after the first invoice is paid (8.3)
    ACCELERATOR    marginal extra commission on quarterly quota credit over 100%
                   (2%) and over 125% (4%), paid the run after the quarter (7.3)
    SPIF           $1,500 per approved claim that meets every test in 6.1
    CLAWBACK       all commission paid on a deal, taken back in the run after a
                   month-end where any invoice under the contract is 90+ days
                   past due (9.1); its collection half is then held

Then every recomputed line is matched to payroll's line for the same run, AE,
deal and line type. Each difference over $1 becomes a finding with the plan
rules behind it.

Out of scope for the sample (no data for them yet): reinstatement after a
clawed-back invoice is paid (9.3) needs AR after the audit date, and
cancellation clawbacks (9.2) need cancellation records.
"""
import datetime as dt
from collections import defaultdict

from .calc import allowed, next_run
from .data import invoice_status, invoices_under_contract, money
from .review import _write

THRESHOLD = 1.00          # a difference above $1 is a finding (scope default)


# ---------------------------------------------------------------- dates

def month_end(year, month):
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    return nxt - dt.timedelta(days=1)


def audit_window(statements, audit_date, run_day=15):
    """(first run, last run): the first run on the statements through the run
    after the audit date (the draft run being checked)."""
    return min(s["run_date"] for s in statements), next_run(audit_date, run_day)


def month_ends_in_window(first_run, last_run):
    """Month-ends whose next run falls in the window: Jun 30 to Oct 31 for Jul 15 to Nov 15."""
    out, d = [], first_run.replace(day=1) - dt.timedelta(days=1)    # the month-end before the first run
    while next_run(d) <= last_run:
        out.append(d)
        nxt = d + dt.timedelta(days=1)
        d = month_end(nxt.year, nxt.month)
    return out


def quarters_in_scope(first_run, audit_date):
    """Quarters fully audited: every month's booking half pays inside the window,
    and the quarter has ended by the audit date. Q3 2026 for the sample
    (Q2's April bookings were paid May 15, before the window)."""
    out = []
    for year in (audit_date.year - 1, audit_date.year):
        for q in range(4):
            start = dt.date(year, 3 * q + 1, 1)
            end = month_end(year, 3 * q + 3)
            if next_run(start) >= first_run and end <= audit_date:
                out.append((start, end))
    return out


# ---------------------------------------------------------------- the plan's lines

def line(run, rep, deal_id, kind, amount, rules=()):
    return {"run_date": run, "rep_id": rep, "deal_id": deal_id, "line_type": kind,
            "amount": money(amount), "rules": list(rules)}


def quarterly_quota(rep, q_start, terms):
    """Plan 7.1 and 7.2. Returns (quota, note)."""
    q = rep["annual_quota_acv"] / 4
    hire = rep["hire_date"]
    if hire > q_start:
        return 0.0, "hired after the quarter began, so no quota (plan 7.2)"
    prev_start = dt.date(q_start.year - (q_start.month == 1), (q_start.month - 4) % 12 + 1, 1)
    if hire > prev_start:      # this is the AE's first full quarter
        return q * terms["ramp_quota_factor"], f"first full quarter, ramp quota {terms['ramp_quota_factor']:.0%} (plan 7.2)"
    return q, ""


def marginal_accelerator(quota, credit, terms):
    """Plan 7.3: extra on credit between 100% and 125% of quota, and above 125%."""
    if not quota:
        return 0.0
    f1, f2 = terms["accel_band1_floor"] * quota, terms["accel_band2_floor"] * quota
    band1 = max(0.0, min(credit, f2) - f1)
    band2 = max(0.0, credit - f2)
    return money(band1 * terms["accel_band1_extra"] + band2 * terms["accel_band2_extra"])


def quota_table(credit_lines, reps, terms, quarters):
    """Per quarter in scope and AE: quota, quota credit (new logo and expansion
    ACV only, 4.1), attainment and the accelerator."""
    out = []
    for q_start, q_end in quarters:
        credit = defaultdict(float)
        for cl in credit_lines:
            if cl["deal_type"] in ("New logo", "Expansion") and q_start <= cl["booking_date"] <= q_end:
                credit[cl["rep_id"]] += cl["credited_acv"]
        for rid, rep in reps.items():
            quota, note = quarterly_quota(rep, q_start, terms)
            c = money(credit[rid])
            out.append({"quarter_start": q_start, "quarter_end": q_end, "rep_id": rid,
                        "rep_name": rep["rep_name"], "quota": quota, "quota_note": note,
                        "quota_credit": c, "attainment": c / quota if quota else 0.0,
                        "accelerator": marginal_accelerator(quota, c, terms),
                        "run_date": next_run(q_end, terms["run_day"])})
    return out


def spif_lines(credit_lines, deals, requests, approved, terms):
    """Plan 6.1 and 6.2: approved claims whose deal meets every 6.1 test on its own."""
    out, kinds = [], {r["request_id"]: r["request_type"] for r in requests}
    for did, calls in approved.items():
        for c in calls:
            if c["call"] != "allow" or kinds.get(c["request_id"]) != "SPIF_CLAIM":
                continue
            cls = [cl for cl in credit_lines if cl["deal_id"] == did]
            cl, deal = cls[0], deals[did]
            meets = (cl["deal_type"] == "New logo" and deal["product"] == terms["spif_product"]
                     and deal["acv"] >= terms["spif_min_acv"]
                     and terms["spif_start"] <= cl["booking_date"] <= terms["spif_end"])
            if meets:
                run = next_run(terms["spif_end"], terms["run_day"])
                out.append(line(run, cl["rep_id"], did, "SPIF", terms["spif_amount"],
                                [("SPIF", "6.1", f"approved claim {c['request_id']}; meets every 6.1 test")]))
    return out


def plan_lines(credit_lines, data, terms, approved, audit_date):
    """Every line the plan pays in the audit window, plus clawback results.

    Returns (lines, clawbacks, risks, quotas):
        clawbacks  [{"deal_id", "month_end", "run_date", "days_past_due", "invoice_id", "amount"}]
        risks      [{"deal_id", "invoice_id", "days_past_due", "paid_so_far"}] at the audit date
        quotas     quota_table() rows
    """
    first_run, last_run = audit_window(data["statements"], audit_date, terms["run_day"])
    in_window = lambda run: run is not None and first_run <= run <= last_run
    lines = []
    for cl in credit_lines:
        if in_window(cl["booking_half_run"]):
            lines.append(line(cl["booking_half_run"], cl["rep_id"], cl["deal_id"], "BOOKING_50",
                              cl["booking_half"], cl["rules"]))
        if in_window(cl["collection_half_run"]):
            lines.append(line(cl["collection_half_run"], cl["rep_id"], cl["deal_id"], "COLLECTION_50",
                              cl["collection_half"], cl["rules"]))

    # Clawbacks (9.1), month-end by month-end.
    clawbacks, risks, clawed = [], [], set()
    for me in month_ends_in_window(first_run, last_run):
        run = next_run(me, terms["run_day"])
        for did, deal in data["deals"].items():
            if did in clawed:
                continue
            open_now = [(inv_id, invoice_status(inv, me)[1])
                        for inv_id, inv in invoices_under_contract(deal, data["invoices"])
                        if invoice_status(inv, me)[0] == "open"]
            worst_id, worst = max(open_now, key=lambda x: x[1], default=("", 0))
            paid_so_far = defaultdict(float)
            for l in lines:
                if l["deal_id"] == did and l["run_date"] <= me:
                    paid_so_far[l["rep_id"]] += l["amount"]
            if not any(paid_so_far.values()):
                continue
            if worst >= terms["clawback_days_past_due"]:
                if allowed(approved, did, "CLAWBACK_WAIVER"):
                    continue
                clawed.add(did)
                why = [("CLAWBACK", "9.1", f"{worst_id} {worst} days past due at {me}")]
                for rep, amt in paid_so_far.items():
                    if in_window(run):
                        lines.append(line(run, rep, did, "CLAWBACK", -amt, why))
                clawbacks.append({"deal_id": did, "month_end": me, "run_date": run, "days_past_due": worst,
                                  "invoice_id": worst_id, "amount": money(sum(paid_so_far.values()))})
                # hold the collection half from the clawback run on (9.1)
                lines = [l for l in lines if not (l["deal_id"] == did and l["line_type"] == "COLLECTION_50"
                                                  and l["run_date"] >= run)]
            elif me == audit_date and 60 <= worst < terms["clawback_days_past_due"]:
                risks.append({"deal_id": did, "invoice_id": worst_id, "days_past_due": worst,
                              "paid_so_far": money(sum(paid_so_far.values()))})

    # Accelerators (7.3) and SPIFs (6.1).
    quotas = quota_table(credit_lines, data["reps"], terms, quarters_in_scope(first_run, audit_date))
    for q in quotas:
        if q["accelerator"] and in_window(q["run_date"]):
            lines.append(line(q["run_date"], q["rep_id"], "", "ACCELERATOR", q["accelerator"],
                              [("ACCELERATOR", "7.3", f"{q['attainment']:.0%} of {q['quota']:,.0f} quota")]))
    lines += [l for l in spif_lines(credit_lines, data["deals"], data["requests"], approved, terms)
              if in_window(l["run_date"])]
    return lines, clawbacks, risks, quotas


# ---------------------------------------------------------------- compare with payroll

def deal_rules(credit_lines, deal_id):
    """Every plan rule calc.py applied to a deal, once each."""
    seen = {}
    for c in credit_lines:
        if c["deal_id"] == deal_id:
            for code, sec, why in c["rules"]:
                seen.setdefault((code, sec, why), None)
    return list(seen)


def spif_failures(cl, deal, terms):
    """Which 6.1 tests a deal fails, in plain words."""
    out = []
    if cl["deal_type"] != "New logo":
        out.append(f"it is {'an' if cl['deal_type'] == 'Expansion' else 'a'} {cl['deal_type'].lower()}, not a new logo")
    if deal["product"] != terms["spif_product"]:
        out.append(f"product is {deal['product']}")
    if deal["acv"] < terms["spif_min_acv"]:
        out.append(f"ACV {deal['acv']:,.0f} is under the {terms['spif_min_acv']:,.0f} minimum")
    if not terms["spif_start"] <= cl["booking_date"] <= terms["spif_end"]:
        out.append(f"booked {cl['booking_date']}, outside the SPIF window")
    return out


def explain(k, paid_lines, p_amt, r_amt, cl, deal, rules, ctx):
    """Plain-language reasons for a difference, each with its plan section."""
    run, rep, did, kind = k
    reasons = [f"{why} (plan {sec})" for code, sec, why in rules]
    if kind == "ACCELERATOR":
        q = ctx["quotas"].get(rep)
        if q:
            reasons = [f"quota credit {q['quota_credit']:,.0f} of {q['quota']:,.0f} quota = {q['attainment']:.0%} "
                       f"for the quarter to {q['quarter_end']}"
                       + (f", {q['quota_note']}" if q["quota_note"] else "")
                       + "; renewals earn no quota credit (plan 4.1); accelerators start above 100% (plan 7.3)"]
        return reasons
    if kind == "SPIF":
        claim = ctx["claims"].get(did)
        fails = spif_failures(cl, deal, ctx["terms"]) if cl and deal else []
        if claim is None:
            reasons = ["no approved SPIF claim (plan 6.2)"]
        elif claim["call"] != "allow":
            reasons = [f"claim {claim['request_id']} rejected (plan {claim['plan_section']})"]
        else:
            reasons = []
        if fails:
            reasons.append("fails plan 6.1: " + ", ".join(fails))
        return reasons
    for p in paid_lines:
        if deal and cl and p["credited_acv"] is not None:
            if abs(p["credited_acv"] - deal["tcv"] * cl["share"]) < 0.01 and deal["tcv"] != deal["acv"]:
                reasons.append(f"base is TCV {p['credited_acv']:,.0f}; plan 2.1 pays on first-year ACV "
                               f"{cl['credited_acv']:,.0f}")
            elif abs(p["credited_acv"] - deal["list_acv"] * cl["share"]) < 0.01 and deal["list_acv"] != deal["acv"]:
                reasons.append(f"base is list ACV {p['credited_acv']:,.0f}; plan 2.1 pays at the contract price "
                               f"{cl['credited_acv']:,.0f}")
    if kind == "COLLECTION_50" and p_amt and not r_amt and deal:
        inv = ctx["invoices"].get(deal["first_invoice_id"])
        if inv and not inv["paid_date"]:
            reasons.append(f"collection half paid before first invoice {deal['first_invoice_id']} was paid (plan 8.3)")
    if kind == "BOOKING_50" and cl and cl["booking_half_run"] > ctx["last_run"]:
        reasons.append(f"due in the {cl['booking_half_run']} run, after this audit window")
    return reasons


def compare(plan, data, credit_lines, audit_date, terms, approved, quotas=(), threshold=THRESHOLD):
    """Match every recomputed line to payroll's. Returns findings, one per
    (run, AE, deal, line type) that either side has, with a flag:

        OK                 difference within the threshold
        MISSING_CLAWBACK   the plan claws back and the draft doesn't
        TIMING             right amount, wrong run (the same line is due in another run)
        CREDIT_MISMATCH    paid to an AE who isn't the account owner, or not paid to the owner
        ACCELERATOR_CHANGE an accelerator differs once attainment is recomputed
        OVERPAID / UNDERPAID  any other difference over the threshold
    """
    first_run, last_run = audit_window(data["statements"], audit_date, terms["run_day"])
    paid = defaultdict(list)
    for s in data["statements"]:
        paid[(s["run_date"], s["rep_id"], s["deal_id"], s["line_type"])].append(s)
    right = {}
    for l in plan:
        k = (l["run_date"], l["rep_id"], l["deal_id"], l["line_type"])
        if k in right:
            right[k] = dict(right[k], amount=money(right[k]["amount"] + l["amount"]))
        else:
            right[k] = l
    paid_amt = {k: money(sum(s["amount"] for s in v)) for k, v in paid.items()}
    right_amt = {k: v["amount"] for k, v in right.items()}
    cl_by = {(c["deal_id"], c["rep_id"]): c for c in credit_lines}
    first_cl = {}
    for c in credit_lines:
        first_cl.setdefault(c["deal_id"], c)
    status = {s["run_date"]: s["status"] for s in data["statements"]}
    kinds = {r["request_id"]: r["request_type"] for r in data["requests"]}
    claims = {c["deal_id"]: c for cs in approved.values() for c in cs if kinds.get(c["request_id"]) == "SPIF_CLAIM"}
    ctx = {"quotas": {q["rep_id"]: q for q in quotas}, "claims": claims, "terms": terms,
           "invoices": data["invoices"], "last_run": last_run}

    def elsewhere(amounts, k, amount):
        """True if the same AE, deal and line type has this amount in another run."""
        return any(x[1:] == k[1:] and x[0] != k[0] and abs(v - amount) < 0.01 for x, v in amounts.items())

    findings = []
    for k in sorted(set(paid) | set(right), key=lambda k: (k[0], k[1], k[2], k[3])):
        run, rep, did, kind = k
        p_amt, r_amt = paid_amt.get(k, 0.0), right_amt.get(k, 0.0)
        diff = money(p_amt - r_amt)
        deal = data["deals"].get(did)
        cl = cl_by.get((did, rep)) or first_cl.get(did)
        rules = deal_rules(credit_lines, did) if did else []
        flag, reasons = "OK", []
        if abs(diff) > threshold:
            if kind == "CLAWBACK" and r_amt < 0 and p_amt == 0:
                flag = "MISSING_CLAWBACK"
                reasons = [f"{why} (plan {sec}); the draft has no clawback" for _, sec, why in right[k]["rules"]]
            elif kind == "ACCELERATOR":
                flag = "ACCELERATOR_CHANGE"
            elif any(code == "CREDIT" for code, _, _ in rules):
                flag = "CREDIT_MISMATCH"
            elif (p_amt and not r_amt and elsewhere(right_amt, k, p_amt)) or \
                    (r_amt and not p_amt and elsewhere(paid_amt, k, r_amt)):
                flag = "TIMING"
                other = sorted(x[0] for x in (right_amt if p_amt else paid_amt) if x[1:] == k[1:] and x[0] != run)
                paid_run, due_run = (run, other[0]) if p_amt else (other[0], run)
                reasons = [f"paid in the {paid_run} run; due in the {due_run} run"]
            else:
                flag = "OVERPAID" if diff > 0 else "UNDERPAID"
            if flag != "MISSING_CLAWBACK":
                reasons = explain(k, paid.get(k, []), p_amt, r_amt, cl, deal, rules, ctx) + reasons
        findings.append({"run_date": run, "status": status.get(run, "draft" if run == last_run else "paid"),
                         "rep_id": rep, "rep_name": data["reps"][rep]["rep_name"], "deal_id": did,
                         "customer": data["customers"][deal["customer_id"]]["customer_name"] if deal else "",
                         "line_type": kind, "paid": p_amt, "recomputed": r_amt, "difference": diff,
                         "flag": flag, "plan_rules": "; ".join(dict.fromkeys(reasons))})
    return findings


def rep_summary(findings, quotas, data, quarter_end):
    """Per AE: quota, credit and attainment the plan's way and as payroll paid it,
    accelerators, and total paid against the plan over the window."""
    first_q = [q for q in quotas if q["quarter_end"] == quarter_end]
    q_start = first_q[0]["quarter_start"] if first_q else None
    # Payroll's quota credit: credited ACV on booking-half lines in the runs that pay that quarter's bookings.
    runs = {next_run(month_end(q_start.year, m)) for m in range(q_start.month, q_start.month + 3)} if q_start else set()
    as_paid = defaultdict(float)
    for s in data["statements"]:
        if s["line_type"] == "BOOKING_50" and s["run_date"] in runs and s["credited_acv"]:
            as_paid[s["rep_id"]] += s["credited_acv"]
    out = []
    for q in first_q:
        rid = q["rep_id"]
        mine = [f for f in findings if f["rep_id"] == rid]
        std_quota = data["reps"][rid]["annual_quota_acv"] / 4
        acc_paid = sum(f["paid"] for f in mine if f["line_type"] == "ACCELERATOR")
        paid, right = money(sum(f["paid"] for f in mine)), money(sum(f["recomputed"] for f in mine))
        out.append({"rep_id": rid, "rep_name": q["rep_name"], "quarter_end": q["quarter_end"],
                    "quota": q["quota"], "quota_note": q["quota_note"], "quota_credit": q["quota_credit"],
                    "attainment": q["attainment"], "quota_credit_as_paid": money(as_paid[rid]),
                    "attainment_as_paid": as_paid[rid] / std_quota if std_quota else 0.0,
                    "accelerator": q["accelerator"], "accelerator_paid": money(acc_paid),
                    "paid": paid, "recomputed": right, "difference": money(paid - right)})
    return out


# ---------------------------------------------------------------- output files

FINDING_COLUMNS = ["run_date", "status", "rep_id", "rep_name", "deal_id", "customer", "line_type", "paid",
                   "recomputed", "difference", "flag", "plan_rules"]
REP_COLUMNS = ["rep_id", "rep_name", "quarter_end", "quota", "quota_note", "quota_credit", "attainment",
               "quota_credit_as_paid", "attainment_as_paid", "accelerator", "accelerator_paid", "paid",
               "recomputed", "difference"]


def _fmt(v):
    if isinstance(v, float):
        return f"{v:.2f}"
    return "" if v is None else str(v)


def write_findings(findings, path):
    _write(path, FINDING_COLUMNS, [{k: _fmt(f[k]) for k in FINDING_COLUMNS} for f in findings])


def write_rep_summary(rows, path):
    out = []
    for r in rows:
        r = dict(r, attainment=f"{r['attainment']:.4f}", attainment_as_paid=f"{r['attainment_as_paid']:.4f}")
        out.append({k: _fmt(r[k]) for k in REP_COLUMNS})
    _write(path, REP_COLUMNS, out)


def totals(findings):
    """Paid, recomputed and net over for the paid runs, the draft run, and all."""
    out = {}
    for name, keep in (("paid_runs", lambda f: f["status"] == "paid"), ("draft", lambda f: f["status"] == "draft"),
                       ("all", lambda f: True)):
        fs = [f for f in findings if keep(f)]
        p, r = money(sum(f["paid"] for f in fs)), money(sum(f["recomputed"] for f in fs))
        out[name] = {"paid": p, "recomputed": r, "net_over": money(p - r),
                     "over": money(sum(f["difference"] for f in fs if f["difference"] > 0)),
                     "under": money(-sum(f["difference"] for f in fs if f["difference"] < 0))}
    return out
