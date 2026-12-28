"""Stage 5: the corrections the draft run needs, and the audit memo draft.

    next_run_corrections.csv  one line per change the draft run needs before it
                              is paid, each with the plan section it rests on.
                              Applying them to the draft gives the recomputed total.
    audit_memo.md             a DRAFT memo to the VP Finance and the Compensation
                              Committee. Every number comes from findings.csv.

The corrections cover the draft run only. They never net past overpayments
against it: whether and how to recover money already paid is for the
Compensation Committee, HR and Payroll under plan 10.2.
"""
import re
from collections import defaultdict

from .data import money
from .review import _write

CORRECTION_COLUMNS = ["run_date", "rep_id", "rep_name", "deal_id", "customer", "line_type", "action",
                      "draft_amount", "corrected_amount", "change", "plan_sections", "reason"]


def plan_sections_in(text):
    """'... (plan 4.3); ... plan 2.1 ...' -> '2.1, 4.3'"""
    return ", ".join(sorted(set(re.findall(r"plan (\d+\.\d+)", text)), key=lambda s: [int(x) for x in s.split(".")]))


def corrections(findings):
    """Every change the draft run needs: add, remove or change a line."""
    out = []
    for f in findings:
        if f["status"] != "draft" or f["flag"] == "OK":
            continue
        if f["paid"] == 0:
            action = "ADD"
        elif f["recomputed"] == 0:
            action = "REMOVE"
        else:
            action = "CHANGE"
        out.append({"run_date": f["run_date"], "rep_id": f["rep_id"], "rep_name": f["rep_name"],
                    "deal_id": f["deal_id"], "customer": f["customer"], "line_type": f["line_type"],
                    "action": action, "draft_amount": f["paid"], "corrected_amount": f["recomputed"],
                    "change": money(f["recomputed"] - f["paid"]),
                    "plan_sections": plan_sections_in(f["plan_rules"]), "reason": f["plan_rules"]})
    return out


def check_corrections(findings, fixes):
    """Apply the corrections to the draft and compare with the recomputed run,
    in total and per AE. Returns a list of problems; empty means they tie."""
    problems = []
    draft = defaultdict(float)
    right = defaultdict(float)
    for f in findings:
        if f["status"] == "draft":
            draft[f["rep_id"]] += f["paid"]
            right[f["rep_id"]] += f["recomputed"]
    for c in fixes:
        draft[c["rep_id"]] += c["change"]
    for rep in sorted(set(draft) | set(right)):
        if abs(money(draft[rep]) - money(right[rep])) > 0.005:
            problems.append(f"{rep}: draft after corrections {draft[rep]:,.2f}, recomputed {right[rep]:,.2f}")
    return problems


def write_corrections(fixes, path):
    rows = [{k: (f"{v:.2f}" if isinstance(v, float) else str(v)) for k, v in c.items()} for c in fixes]
    _write(path, CORRECTION_COLUMNS, rows)


# ---------------------------------------------------------------- the memo

def by_error(findings):
    """One row per deal (or per AE's accelerator) with any finding: what went
    wrong and the net dollars, largest first. Sums to the total net over."""
    groups = {}
    for f in findings:
        if f["flag"] == "OK":
            continue
        key = f["deal_id"] or f"{f['rep_name']} accelerator"
        g = groups.setdefault(key, {"item": key, "customer": f["customer"] or f["rep_name"], "net": 0.0,
                                    "flags": [], "reasons": []})
        g["net"] = money(g["net"] + f["difference"])
        g["flags"].append(f["flag"])
        g["reasons"] += [r for r in f["plan_rules"].split("; ") if r]
    rows = []
    for g in groups.values():
        g["flags"] = list(dict.fromkeys(g["flags"]))
        g["reasons"] = list(dict.fromkeys(g["reasons"]))
        rows.append(g)
    return sorted(rows, key=lambda g: (-g["net"], g["item"]))


def _usd(x):
    return f"-${-x:,.0f}" if x < 0 else f"${x:,.0f}"


def _usd2(x):
    return f"-${-x:,.2f}" if x < 0 else f"${x:,.2f}"


def open_questions(calls, unsupported, rep_names):
    """Questions only the Committee can answer, from the run's own items."""
    qs = []
    for c in calls:
        if c["rating"] in ("medium", "low"):
            qs.append(f"{c['request_id']} ({c['deal_id']}) was rated {c['rating']}: confirm the record it rests on. "
                      f"{c['reason'].rstrip('.')}.")
    for u in unsupported:
        qs.append(f"Who approved the {_usd2(u['amount'])} in {rep_names.get(u['rep_id'], u['rep_id'])}'s "
                  f"{u['run_date']} register total that no statement line supports, if anyone.")
    qs += ["Whether to keep auditing paid runs, or only the draft before each run is paid.",
           "Whether a $1 difference is the right threshold, or a floor such as $100 suits the team better."]
    return qs


def memo_markdown(audit_date, findings, totals, reps, fixes, approved, requests, risks, queue,
                  unsupported, clawbacks, rep_names=None):
    """The audit memo draft. Every figure is computed here from findings.csv's rows."""
    t_paid, t_draft, t_all = totals["paid_runs"], totals["draft"], totals["all"]
    calls = sorted((c for cs in approved.values() for c in cs), key=lambda c: (c["call"] != "reject", c["request_id"]))
    req = {r["request_id"]: r for r in requests}
    pct = t_paid["net_over"] / t_paid["paid"] if t_paid["paid"] else 0
    first_run = min(f["run_date"] for f in findings)
    paid_runs = sorted({f["run_date"] for f in findings if f["status"] == "paid"})
    draft_run = max(f["run_date"] for f in findings)
    biggest = by_error(findings)[0]
    rep_names = rep_names or {}

    md = [
        "DRAFT: FOR REVIEW BY THE COMPENSATION COMMITTEE. NOT FOR DISTRIBUTION TO SALES STAFF.",
        "",
        f"# Commission audit memo: runs {first_run:%b} {first_run.day} to {draft_run:%b} {draft_run.day}, {draft_run.year}",
        "",
        "To: VP Finance; Compensation Committee (VP Sales, VP Finance)  ",
        "From: Sales commission audit agent (draft for a person to review)  ",
        f"Audit date: {audit_date}  ",
        f"Open review items: {len(queue)} (this memo stays DRAFT until they are cleared)",
        "",
        "Synthetic demo data for Lumina Streaming Co. Not legal, tax or wage-law advice.",
        "",
        "## Summary",
        "",
        f"Payroll paid or drafted {_usd(t_all['paid'])} in commission across {len(paid_runs) + 1} runs, "
        f"against {_usd(t_all['recomputed'])} the plan allows: {_usd(t_all['net_over'])} too much.",
        "",
        f"- **Already paid ({', '.join(f'{d:%b} {d.day}' for d in paid_runs)}):** {_usd(t_paid['paid'])} paid against "
        f"{_usd(t_paid['recomputed'])}, net over {_usd(t_paid['net_over'])} ({pct:.0%}). "
        f"Gross over {_usd(t_paid['over'])}, under {_usd(t_paid['under'])}.",
        f"- **{draft_run:%b} {draft_run.day} draft, not yet paid:** {_usd(t_draft['paid'])} drafted against "
        f"{_usd(t_draft['recomputed'])}, net over {_usd(t_draft['net_over'])}. "
        f"The {len(fixes)} corrections in next_run_corrections.csv fix it before it is paid.",
        f"- **Largest single item:** {biggest['item']} {biggest['customer']}, {_usd(biggest['net'])}: "
        f"{biggest['reasons'][0]}.",
    ]
    if unsupported:
        md.append(f"- **Outside the statements:** " + "; ".join(
            f"{rep_names.get(u['rep_id'], u['rep_id'])}'s {u['run_date']} register total includes "
            f"{_usd2(u['amount'])} that no statement line supports"
            for u in unsupported) + ".")
    md += ["",
           f"Recovering the {_usd(t_paid['net_over'])} already paid is a decision for the Compensation Committee, "
           "HR and Payroll under plan 10.2. Wage law limits how commission can be taken back, and it differs by "
           "state. This memo sizes the amounts and recommends nothing about deductions.",
           "", "## Findings by error", "",
           "| Item | Customer or AE | Net over (under) | What went wrong |", "|---|---|---:|---|"]
    for g in by_error(findings):
        md.append(f"| {g['item']} | {g['customer']} | {_usd(g['net'])} | {'; '.join(g['reasons'])} |")
    md.append(f"| **Total** | | **{_usd(t_all['net_over'])}** | |")

    md += ["", "## Findings by AE", "",
           "| AE | Q3 attainment, plan | Q3 attainment, as paid | Paid | Plan allows | Difference |",
           "|---|---:|---:|---:|---:|---:|"]
    for r in sorted(reps, key=lambda r: -r["difference"]):
        att = f"{r['attainment']:.0%}" + (" of ramp quota" if r["quota_note"].startswith("first full") else "")
        md.append(f"| {r['rep_name']} | {att} | {r['attainment_as_paid']:.0%} | {_usd(r['paid'])} | "
                  f"{_usd(r['recomputed'])} | {_usd(r['difference'])} |")
    md += ["", "Attainment as paid is credited ACV on payroll's booking lines for Q3 bookings, renewals included, "
           "over the standard quarterly quota. Renewals earn no quota credit (plan 4.1)."]

    md += ["", f"## Corrections to the {draft_run:%b} {draft_run.day} draft", "",
           "| Action | AE | Deal | Line | Draft | Corrected | Change | Plan |", "|---|---|---|---|---:|---:|---:|---|"]
    for c in fixes:
        md.append(f"| {c['action']} | {c['rep_name']} | {c['deal_id']} {c['customer']} | {c['line_type']} | "
                  f"{_usd2(c['draft_amount'])} | {_usd2(c['corrected_amount'])} | {_usd2(c['change'])} | {c['plan_sections']} |")
    md.append(f"| | | | **Total** | **{_usd2(t_draft['paid'])}** | **{_usd2(t_draft['recomputed'])}** | "
              f"**{_usd2(money(t_draft['recomputed'] - t_draft['paid']))}** | |")

    md += ["", "## Exception requests decided", "",
           "| Request | Deal | Asked for | Call | Plan | Approved by | Reason |", "|---|---|---|---|---|---|---|"]
    for c in calls:
        r = req[c["request_id"]]
        md.append(f"| {c['request_id']} | {c['deal_id']} | {r['requested_treatment']} | {c['call']} ({c['rating']}) | "
                  f"{c['plan_section']} | {c['approved_by']}, {c['approved_at'][:10]} | {c['reason'].replace('|', '/')} |")
    missing = [r for r in requests if r["request_id"] not in {c["request_id"] for c in calls}]
    for r in missing:
        md.append(f"| {r['request_id']} | {r['deal_id']} | {r['requested_treatment']} | no approved call | | | "
                  "The plan's default stands until a person approves a call |")

    md += ["", "## Clawbacks and clawback risk", ""]
    for c in clawbacks:
        md.append(f"- **{c['deal_id']}:** {c['invoice_id']} was {c['days_past_due']} days past due at {c['month_end']}; "
                  f"{_usd2(c['amount'])} is recovered in the {c['run_date']} run (plan 9.1).")
    for r in risks:
        item = next((q for q in queue if q["flag"] == "CLAWBACK_RISK" and q["item"] == r["deal_id"]), None)
        md.append(f"- **Risk, {r['deal_id']}:** {item['detail'] if item else r['invoice_id']}.")
    if not clawbacks and not risks:
        md.append("- None.")

    md += ["", "## Open questions for the Committee", "",
           f"1. Whether and how to recover the {_usd(t_paid['net_over'])} already overpaid (plan 10.2), with HR and Payroll."
           ] + [f"{n}. {q}" for n, q in enumerate(open_questions(calls, unsupported, rep_names), start=2)] + [

           "", "## How this was produced", "",
           "Python recomputed every payout line from comp_plan_fy2026.md, the CRM, the customer master and the "
           "invoice files. Claude Code proposed a call on each exception request; a person approved the calls before "
           "they were used. Every figure here is from findings.csv, rep_summary.csv and next_run_corrections.csv in "
           "the same folder. Nothing was sent to payroll, the CRM or any sales staff."]
    return "\n".join(md) + "\n"
