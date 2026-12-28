"""Command line.

Run the audit at a month-end (uses data/approved_exceptions.csv by default):
    python3 -m commission_audit 2026-10-31
    python3 -m commission_audit 2026-10-31 --approved examples/sample-run/approved_exceptions.csv

Files written to output/<audit date>/:
    findings.csv     one row per payout line: paid against recomputed, the difference,
                     a flag and every plan rule behind it
    rep_summary.csv  per AE: quota, credit and attainment the plan's way and as paid,
                     accelerators, and total paid against the plan
    review_queue.csv what a person must clear, largest dollar effect first
    next_run_corrections.csv  every change the draft run needs before it is paid
    audit_memo.md    DRAFT memo to the VP Finance and the Compensation Committee
    tieout.md        every check of the run, each PASS, FLAG or FAIL

Approve Claude Code's exception calls after a person has reviewed them
(writes data/approved_exceptions.csv and adds to data/approval_log.csv):
    python3 -m commission_audit approve output/exception_calls.csv --by "Your Name" --note "why"
"""
import argparse
import sys
from pathlib import Path

from . import calc, memo, payout, review, tieout
from .data import DATA_DIR, day, load_all, load_requests
from .terms import TermsMismatch, check_terms, load_terms


def shown(path):
    """A path as the person typed it, or relative to where they are."""
    try:
        return str(Path(path).resolve().relative_to(Path.cwd()))
    except ValueError:
        return str(path)


def run_approve(argv):
    p = argparse.ArgumentParser(prog="python3 -m commission_audit approve")
    p.add_argument("calls", help="a reviewed exception_calls.csv")
    p.add_argument("--by", required=True, help="the approver's name, recorded with every call")
    p.add_argument("--note", default="", help="why, or what was changed")
    p.add_argument("--approved", default=review.APPROVED_FILE, type=Path, help="approved calls file to write")
    a = p.parse_args(argv)
    try:
        n = review.approve(a.calls, load_requests(), a.by, a.note, a.approved)
    except ValueError as err:
        print(f"Not approved: {err}")
        return 1
    print(f"Approved {n} exception calls by {a.by.strip()} into {shown(a.approved)}")
    print(f"Logged in {shown(review.approval_log_path(a.approved))}")
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "approve":
        return run_approve(argv[1:])

    p = argparse.ArgumentParser(prog="python3 -m commission_audit")
    p.add_argument("audit_date", help="month-end the audit runs at, e.g. 2026-10-31")
    p.add_argument("--approved", default=review.APPROVED_FILE, type=Path,
                   help="approved exception calls (default data/approved_exceptions.csv)")
    p.add_argument("--data", default=DATA_DIR, type=Path, help="data folder (default data/)")
    p.add_argument("--out", default=Path("output"), type=Path, help="output folder (default output/)")
    a = p.parse_args(argv)

    audit_date = day(a.audit_date)
    out = a.out / a.audit_date

    # 1. Plan terms first: a mistyped rate would make every number wrong.
    try:
        checked = check_terms(load_terms(a.data / "plan_terms.csv"), a.data / "comp_plan_fy2026.md")
    except TermsMismatch as e:
        print(e, file=sys.stderr)
        return 2
    print(f"PASS  plan_terms.csv matches the plan text  {len(checked)} terms")

    # 2. Load and tie out. A FAIL stops the run.
    data = load_all(a.data)
    results, flags, ok = tieout.run_checks(data, audit_date, a.data)
    for r in results:
        print(f"{r['status']:4}  {r['check']}  {r['detail']}")
    if not ok:
        tieout.write_tieout(results, out, audit_date)
        print("TIEOUT_FAIL: fix the data before the commission math runs", file=sys.stderr)
        return 1

    # 3. Approved exception calls only, then the plan's defaults.
    approved = review.load_approved(a.approved, data["requests"])
    n_calls = sum(len(v) for v in approved.values())
    print(f"{n_calls} of {len(data['requests'])} exception requests have an approved call ({shown(a.approved)})")
    terms = load_terms(a.data / "plan_terms.csv")
    credit_lines = calc.apply_defaults(data, terms, approved)

    # 4. Every line the plan pays, compared with payroll's.
    plan, clawbacks, risks, quotas = payout.plan_lines(credit_lines, data, terms, approved, audit_date)
    findings = payout.compare(plan, data, credit_lines, audit_date, terms, approved, quotas)
    quarter_ends = sorted({q["quarter_end"] for q in quotas})
    reps = payout.rep_summary(findings, quotas, data, quarter_ends[-1]) if quarter_ends else []
    tot = payout.totals(findings)

    # 5. The review queue: every item a person must clear.
    deal_dollars = {}
    for f in findings:
        if f["deal_id"] and f["difference"] > 0:
            deal_dollars[f["deal_id"]] = deal_dollars.get(f["deal_id"], 0.0) + f["difference"]
    req_dollars = {r["request_id"]: deal_dollars.get(r["deal_id"], 0.0) for r in data["requests"]}
    queue = [review.queue_item(f["flag"], f"{f['run_date']} {f['rep_id']}", f["detail"], f["amount"],
                               "Find the approval behind the payment or recover it", f["rep_id"])
             for f in flags]
    queue += review.exception_items(data["requests"], approved, req_dollars)
    queue += review.finding_items(findings, data["statements"], risks, data["customers"], data["deals"])

    out.mkdir(parents=True, exist_ok=True)
    payout.write_findings(findings, out / "findings.csv")
    payout.write_rep_summary(reps, out / "rep_summary.csv")
    review.write_review_queue(queue, out / "review_queue.csv")

    # 6. Corrections to the draft run, checked to tie, and the memo draft.
    fixes = memo.corrections(findings)
    problems = memo.check_corrections(findings, fixes)
    if problems:
        print("Corrections don't tie to the recomputed draft run:", *problems, sep="\n  ", file=sys.stderr)
        return 3
    memo.write_corrections(fixes, out / "next_run_corrections.csv")
    (out / "audit_memo.md").write_text(memo.memo_markdown(audit_date, findings, tot, reps, fixes, approved,
                                                          data["requests"], risks, review.sort_queue(queue),
                                                          flags, clawbacks,
                                                          {k: r["rep_name"] for k, r in data["reps"].items()}),
                                       encoding="utf-8")
    extra = [
        ("Plan terms", [f"- PASS: {len(checked)} terms in plan_terms.csv match comp_plan_fy2026.md"]),
        ("Totals", [f"- {name.replace('_', ' ')}: paid {t['paid']:,.2f}, plan allows {t['recomputed']:,.2f}, "
                    f"net over {t['net_over']:,.2f} (over {t['over']:,.2f}, under {t['under']:,.2f})"
                    for name, t in tot.items()]),
        ("Draft run corrections", [f"- PASS: {len(fixes)} corrections turn the draft into the recomputed run "
                                   f"({tot['draft']['paid']:,.2f} to {tot['draft']['recomputed']:,.2f})"]),
        ("Clawbacks", [f"- {c['deal_id']}: {c['invoice_id']} {c['days_past_due']} days past due at {c['month_end']}; "
                       f"{c['amount']:,.2f} recovered in the {c['run_date']} run" for c in clawbacks] or ["- none"]),
        ("Clawback risk (60 to 89 days past due)",
         [f"- {r['deal_id']}: {r['invoice_id']} {r['days_past_due']} days past due" for r in risks] or ["- none"]),
    ]
    tieout.write_tieout(results, out, audit_date, extra)

    print(f"{len(findings)} payout lines, {sum(f['flag'] != 'OK' for f in findings)} with findings; "
          f"{len(queue)} review-queue items")
    for name, t in tot.items():
        print(f"  {name:9}  paid {t['paid']:>11,.2f}  plan {t['recomputed']:>11,.2f}  net over {t['net_over']:>10,.2f}")
    print(f"wrote {shown(out)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
