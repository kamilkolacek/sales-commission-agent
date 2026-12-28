"""Stage 3: Claude Code's exception calls, a person's approval, and the review queue.

The flow:

    1. /exception-review (in Claude Code) writes output/exception_calls.csv:
       one row per manager request with the plan section that decides it, a
       call (allow or reject), a rating (high, medium, low) and a one-line
       reason that quotes the section.
    2. A person reads the calls, edits any they disagree with, then runs
           python3 -m commission_audit approve output/exception_calls.csv --by "Name" --note "..."
       which copies them into data/approved_exceptions.csv with the approver's
       name, the date and the note, and adds a line per request to
       data/approval_log.csv (added to, never rewritten).
    3. calc.py uses ONLY approved calls. A request with no approved call
       changes nothing (the plan's default stands) and goes to the review queue.

Claude never changes a deal, an amount or a date, and never adds or drops a
request: the approve step checks the calls file against the requests file and
refuses one that changed anything but the call itself.
"""
import csv
from datetime import datetime
from pathlib import Path

from .data import DATA_DIR, read_csv
from .safe_csv import safe_row
from .terms import plan_sections

APPROVED_FILE = DATA_DIR / "approved_exceptions.csv"

# Copied from comp_exceptions_requested.csv; Claude may not change these.
FIXED_COLUMNS = ["request_id", "deal_id", "request_type", "requested_treatment"]
# Claude's call; the reviewer may edit these before approving.
CALL_COLUMNS = ["plan_section", "call", "rating", "reason"]
CLAUDE_COLUMNS = FIXED_COLUMNS + CALL_COLUMNS
APPROVED_COLUMNS = CLAUDE_COLUMNS + ["approved_by", "approved_at", "note"]
LOG_COLUMNS = ["approved_at", "approved_by", "request_id", "deal_id", "previous_call", "call",
               "action", "note"]
CALLS = ("allow", "reject")
RATINGS = ("high", "medium", "low")


def check_calls(calls, requests, plan_path=DATA_DIR / "comp_plan_fy2026.md"):
    """Every reason a calls file can't be used, as plain sentences. Empty = fine."""
    problems = []
    sections = plan_sections(plan_path)
    by_id = {}
    for c in calls:
        missing = [k for k in CLAUDE_COLUMNS if k not in c]
        if missing:
            return [f"the file is missing column(s): {', '.join(missing)}"]
        if c["request_id"] in by_id:
            problems.append(f"{c['request_id']} appears more than once")
        by_id[c["request_id"]] = c
    request_ids = {r["request_id"] for r in requests}
    for extra in sorted(set(by_id) - request_ids):
        problems.append(f"{extra} is not a request (requests may not be added)")
    for r in requests:
        c = by_id.get(r["request_id"])
        if c is None:
            problems.append(f"{r['request_id']} has no call (requests may not be dropped)")
            continue
        for k in FIXED_COLUMNS:
            if c[k] != r[k]:
                problems.append(f"{r['request_id']}: {k} '{c[k]}' differs from the request "
                                f"'{r[k]}' (only the call may change)")
        if c["call"] not in CALLS:
            problems.append(f"{r['request_id']}: call '{c['call']}' is not allow or reject")
        if c["rating"] not in RATINGS:
            problems.append(f"{r['request_id']}: rating '{c['rating']}' is not high, medium or low")
        if c["plan_section"] not in sections:
            problems.append(f"{r['request_id']}: plan section '{c['plan_section']}' is not in the plan")
        if not c["reason"].strip():
            problems.append(f"{r['request_id']}: the reason is blank")
    return problems


def _write(path, columns, rows, append=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not path.exists() or not append
    with open(path, "a" if append else "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=columns)
        if new_file:
            w.writeheader()
        for r in rows:
            w.writerow(safe_row({k: r.get(k, "") for k in columns}))


def approval_log_path(approved_path):
    """The log sits next to the approved file: approval_log.csv."""
    return Path(approved_path).with_name("approval_log.csv")


def approve(calls_path, requests, by, note="", approved_path=APPROVED_FILE, now=None,
            plan_path=DATA_DIR / "comp_plan_fy2026.md"):
    """Copy reviewed calls into approved_exceptions.csv with approver, date and
    note, and log each request. Returns the number of calls approved.
    Raises ValueError if the approver is blank or the file breaks a rule."""
    by = (by or "").strip()
    if not by:
        raise ValueError("an approver's name is required (--by)")
    calls = read_csv(calls_path)
    problems = check_calls(calls, requests, plan_path)
    if problems:
        raise ValueError("the calls file can't be approved:\n  " + "\n  ".join(problems))

    stamp = (now or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    approved_path = Path(approved_path)
    before = {r["request_id"]: r for r in read_csv(approved_path)} if approved_path.exists() else {}
    rows, log = [], []
    for c in calls:
        rows.append({**c, "approved_by": by, "approved_at": stamp, "note": note})
        old = before.get(c["request_id"])
        log.append({"approved_at": stamp, "approved_by": by, "request_id": c["request_id"],
                    "deal_id": c["deal_id"], "previous_call": old["call"] if old else "",
                    "call": c["call"],
                    "action": "new" if old is None else ("same" if old["call"] == c["call"] else "changed"),
                    "note": note})
    _write(approved_path, APPROVED_COLUMNS, rows)
    _write(approval_log_path(approved_path), LOG_COLUMNS, log, append=True)
    return len(rows)


def load_approved(path=APPROVED_FILE, requests=None):
    """Approved calls in the shape calc.py reads: {deal_id: [call, ...]}.

    Only rows with an approver's name count. A missing file returns {}, so
    every request is treated as not approved and the plan's defaults stand.
    If requests are given, a row whose fixed columns don't match its request
    is ignored (it was edited after approval).
    """
    path = Path(path)
    if not path.exists():
        return {}
    fixed = {r["request_id"]: r for r in (requests or [])}
    out = {}
    for r in read_csv(path):
        if not r.get("approved_by", "").strip() or r.get("call") not in CALLS:
            continue
        if fixed and any(r[k] != fixed.get(r["request_id"], {}).get(k) for k in FIXED_COLUMNS):
            continue
        out.setdefault(r["deal_id"], []).append(dict(r))
    return out


# ---------------------------------------------------------------- review queue

QUEUE_COLUMNS = ["flag", "item", "rep_id", "detail", "dollar_effect", "action_needed"]
STOP_FLAGS = ("TERMS_MISMATCH", "TIEOUT_FAIL")


def queue_item(flag, item, detail, dollars, action, rep_id=""):
    return {"flag": flag, "item": item, "rep_id": rep_id, "detail": detail,
            "dollar_effect": round(abs(dollars), 2), "action_needed": action}


def exception_items(requests, approved, dollar_effect=None):
    """EXCEPTION_JUDGMENT items: a request with no approved call, a rejection
    (where a rep will push back), or a call rated medium or low.

    dollar_effect: optional {request_id: dollars} from stage 4, for sorting.
    """
    dollar_effect = dollar_effect or {}
    calls = {c["request_id"]: c for cs in approved.values() for c in cs}
    items = []
    for r in requests:
        rid, c = r["request_id"], calls.get(r["request_id"])
        money = dollar_effect.get(rid, 0.0)
        if c is None:
            items.append(queue_item("EXCEPTION_JUDGMENT", rid, f"{r['deal_id']}: no approved call on "
                                    f"'{r['requested_treatment']}'; the plan's default stands", money,
                                    "Review Claude Code's call and approve it"))
            continue
        why = []
        if c["call"] == "reject":
            why.append("rejected")
        if c["rating"] in ("medium", "low"):
            why.append(f"rated {c['rating']}")
        if why:
            items.append(queue_item("EXCEPTION_JUDGMENT", rid,
                                    f"{r['deal_id']} {', '.join(why)} (plan {c['plan_section']}, approved by "
                                    f"{c['approved_by']}): {c['reason']}", money,
                                    "Tell the requesting manager the outcome" if c["call"] == "reject"
                                    else "Check the support behind the call"))
    return items


def sort_queue(queue):
    """Stops first, then largest dollar effect first."""
    return sorted(queue, key=lambda q: (q["flag"] not in STOP_FLAGS, -q["dollar_effect"], q["item"]))


def write_review_queue(queue, path):
    rows = [{**q, "dollar_effect": f"{q['dollar_effect']:.2f}"} for q in sort_queue(queue)]
    _write(path, QUEUE_COLUMNS, rows)


def finding_items(findings, statements, clawback_risks, customers, deals, threshold=1.0):
    """Review-queue items from stage 4: one per flag and deal (or per AE for
    accelerators), with the dollars that would change hands.

        MISSING_CLAWBACK, TIMING, CREDIT_MISMATCH, ACCELERATOR_CHANGE,
        OVERPAID, UNDERPAID, CLAWBACK_RISK
    """
    groups = {}
    for f in findings:
        if f["flag"] == "OK":
            continue
        key = (f["flag"], f["deal_id"] or f"{f['rep_id']} accelerator")
        groups.setdefault(key, []).append(f)
    actions = {
        "MISSING_CLAWBACK": "Add the clawback to the draft run before it is paid",
        "TIMING": "Move the line to the run it belongs in",
        "CREDIT_MISMATCH": "Move the credit to the account owner, or attach an approved reassignment",
        "ACCELERATOR_CHANGE": "Correct the accelerator; recovery of any amount paid is for HR and Payroll (plan 10.2)",
        "OVERPAID": "Correct the line; recovery of any amount paid is for HR and Payroll (plan 10.2)",
        "UNDERPAID": "Pay the difference in the next run",
    }
    items = []
    for (flag, item), fs in groups.items():
        over = sum(f["difference"] for f in fs if f["difference"] > 0)
        under = -sum(f["difference"] for f in fs if f["difference"] < 0)
        reps = sorted({f["rep_id"] for f in fs})
        runs = sorted({str(f["run_date"]) for f in fs})
        who = fs[0]["customer"] or fs[0]["rep_name"]
        reasons = dict.fromkeys(part for f in fs for part in f["plan_rules"].split("; ") if part)
        detail = f"{who}, {', '.join(runs)}: " + "; ".join(reasons)
        if threshold < max(over, under):
            items.append(queue_item(flag, item, detail, max(over, under), actions[flag], ",".join(reps)))
    for r in clawback_risks:
        deal = deals[r["deal_id"]]
        paid = sum(s["amount"] for s in statements if s["deal_id"] == r["deal_id"] and s["line_type"] != "CLAWBACK")
        items.append(queue_item(
            "CLAWBACK_RISK", r["deal_id"],
            f"{customers[deal['customer_id']]['customer_name']}: {r['invoice_id']} {r['days_past_due']} days past due "
            f"at the audit date; payroll has paid {paid:,.2f} on the deal (the plan allows {r['paid_so_far']:,.2f} so far). "
            f"Clawed back at the next month-end if still unpaid (plan 9.1)",
            paid, "Watch the invoice; tell the AE's manager", deal["rep_id"]))
    return items
