"""Stage 1 checks: does the data hang together before any commission math?

Each check returns one result: PASS, FAIL or FLAG.
    FAIL  the data can't be trusted, so the run stops (TIEOUT_FAIL)
    FLAG  the data is usable, but a person must look at one item, which goes
          to the review queue (for example UNSUPPORTED_PAYMENT: payroll paid
          more than the statements support)

The checks (scope test 1):
    1. every input file is there and has rows
    2. every statement line names a real rep, and a real deal (accelerators
       are per rep, so they have no deal)
    3. every deal names a real customer and real AEs, and every account owner
       in the customer master is an AE on the roster
    4. every deal's first invoice exists and belongs to the deal's customer
       (a deal that starts after the audit date may have none yet)
    5. every exception request points at a real deal
    6. statement lines add up to the payroll register for every rep and run
"""
from collections import defaultdict
from pathlib import Path

from .data import DATA_DIR, INPUT_FILES, money


def _result(name, problems, status_if_problem="FAIL", detail_ok=""):
    """Build one check result from a list of problem strings."""
    if problems:
        return {"check": name, "status": status_if_problem, "detail": f"{len(problems)} problem(s)",
                "items": problems}
    return {"check": name, "status": "PASS", "detail": detail_ok, "items": []}


def check_files(data_dir=DATA_DIR):
    problems = []
    for name in INPUT_FILES:
        path = Path(data_dir) / name
        if not path.exists():
            problems.append(f"{name} is missing")
        elif len(path.read_text(encoding="utf-8").strip().splitlines()) < 2:
            problems.append(f"{name} has no rows")
    return _result("Every input file loads", problems, detail_ok=f"{len(INPUT_FILES)} files")


def check_statement_lines(data):
    problems = []
    for s in data["statements"]:
        if s["rep_id"] not in data["reps"]:
            problems.append(f"{s['line_id']}: rep {s['rep_id']} is not on the roster")
        if s["line_type"] == "ACCELERATOR":
            continue
        if s["deal_id"] not in data["deals"]:
            problems.append(f"{s['line_id']}: deal {s['deal_id'] or '(blank)'} is not in the CRM")
    return _result("Every statement line ties to a deal and an AE", problems,
                   detail_ok=f"{len(data['statements'])} lines")


def check_deals(data):
    problems = []
    rep_names = {r["rep_name"] for r in data["reps"].values()}
    for did, d in data["deals"].items():
        if d["customer_id"] not in data["customers"]:
            problems.append(f"{did}: customer {d['customer_id']} is not in either customer file")
        for rid in (d["rep_id"], d["split_rep_id"]):
            if rid and rid not in data["reps"]:
                problems.append(f"{did}: AE {rid} is not on the roster")
    for cid, c in data["customers"].items():
        if c["account_owner"] not in rep_names:
            problems.append(f"{cid}: account owner {c['account_owner']} is not on the AE roster")
        if c["parent_customer_id"] and c["parent_customer_id"] not in data["customers"]:
            problems.append(f"{cid}: parent {c['parent_customer_id']} is not in the customer files")
    return _result("Every deal ties to a customer and an AE", problems,
                   detail_ok=f"{len(data['deals'])} deals, {len(data['customers'])} customers")


def check_first_invoices(data, audit_date):
    problems, none_yet = [], []
    for did, d in data["deals"].items():
        inv_id = d["first_invoice_id"]
        if not inv_id:
            if d["start_date"] > audit_date:
                none_yet.append(did)
            else:
                problems.append(f"{did}: started {d['start_date']} but names no first invoice")
            continue
        inv = data["invoices"].get(inv_id)
        if not inv:
            problems.append(f"{did}: first invoice {inv_id} is not in the DSO or new-logo invoice files")
        elif inv["customer_id"] != d["customer_id"]:
            problems.append(f"{did}: first invoice {inv_id} belongs to {inv['customer_id']}, "
                            f"not {d['customer_id']}")
    note = f"{len(data['deals']) - len(none_yet)} first invoices found"
    if none_yet:
        note += f"; no invoice yet for deals starting after {audit_date}: {', '.join(none_yet)}"
    return _result("Every first invoice ties to the invoice files", problems, detail_ok=note)


def check_requests(data):
    problems = [f"{r['request_id']}: deal {r['deal_id']} is not in the CRM"
                for r in data["requests"] if r["deal_id"] not in data["deals"]]
    return _result("Every exception request ties to a deal", problems,
                   detail_ok=f"{len(data['requests'])} requests")


def register_differences(data):
    """{(run_date, rep_id): (statement total, register total)} for every rep and run."""
    lines, reg = defaultdict(float), defaultdict(float)
    for s in data["statements"]:
        lines[(s["run_date"], s["rep_id"])] += s["amount"]
    for r in data["register"]:
        reg[(r["run_date"], r["rep_id"])] += r["total_paid"]
    return {k: (money(lines.get(k, 0.0)), money(reg.get(k, 0.0))) for k in sorted(set(lines) | set(reg))}


def check_register(data):
    """Statements vs the payroll register, per rep per run.

    Register higher than the statements: payroll paid money no line supports.
    That's a FLAG (UNSUPPORTED_PAYMENT), because the lines themselves still tie.
    Statements higher than the register, or a rep missing from one side: FAIL.
    """
    fails, flags = [], []
    notes = {(r["run_date"], r["rep_id"]): r["note"] for r in data["register"]}
    for (run, rep), (stmt, reg) in register_differences(data).items():
        diff = money(reg - stmt)
        if diff == 0:
            continue
        if diff > 0 and stmt > 0:
            note = notes.get((run, rep)) or "no note"
            flags.append({"flag": "UNSUPPORTED_PAYMENT", "run_date": run, "rep_id": rep, "amount": diff,
                          "detail": f"{run} {rep}: register {reg:,.2f}, statements {stmt:,.2f}, "
                                    f"{diff:,.2f} unsupported ({note})"})
        else:
            fails.append(f"{run} {rep}: register {reg:,.2f}, statements {stmt:,.2f}")
    result = _result("Statements add up to the payroll register", fails,
                     detail_ok=f"{len(register_differences(data))} rep-runs")
    if not fails and flags:
        result.update(status="FLAG", detail=f"{len(flags)} unsupported payment(s)",
                      items=[f["detail"] for f in flags])
    return result, flags


def run_checks(data, audit_date, data_dir=DATA_DIR):
    """Run every stage 1 check. Returns (results, flags, ok).

    ok is False when any check FAILs; the run should stop there.
    flags are review-queue items (UNSUPPORTED_PAYMENT) for later stages.
    """
    results = [check_files(data_dir), check_statement_lines(data), check_deals(data),
               check_first_invoices(data, audit_date), check_requests(data)]
    reg_result, flags = check_register(data)
    results.append(reg_result)
    ok = all(r["status"] != "FAIL" for r in results)
    return results, flags, ok


def write_tieout(results, out_dir, audit_date, extra_sections=()):
    """Write tieout.md: a PASS/FAIL/FLAG table, then the detail of each check.

    extra_sections: (heading, list of lines) pairs that later stages add.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    md = [f"# Tie-out: commission audit at {audit_date}", "",
          "Synthetic demo data for Lumina Streaming Co. A FAIL stops the run; a FLAG goes to the review queue.",
          "", "| Check | Result | Detail |", "|---|---|---|"]
    for r in results:
        md.append(f"| {r['check']} | {r['status']} | {r['detail']} |")
    for r in results:
        if r["items"]:
            md += ["", f"## {r['check']}: {r['status']}", ""] + [f"- {i}" for i in r["items"]]
    for heading, lines in extra_sections:
        md += ["", f"## {heading}", ""] + list(lines)
    (out_dir / "tieout.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return out_dir / "tieout.md"
