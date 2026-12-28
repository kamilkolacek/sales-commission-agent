"""Stage 5 tests: the corrections, the memo draft and the saved sample run.

    Test 9  next_run_corrections.csv turns the Nov 15 draft into the plan's $5,328,
            and the memo says DRAFT with every number equal to findings.csv

Plus: output CSVs escape spreadsheet formulas, and the saved sample run in
examples/sample-run/2026-10-31/ matches a fresh run byte for byte.
"""
import csv
import re
import subprocess
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

from commission_audit import memo
from commission_audit.data import read_csv
from commission_audit.safe_csv import safe_cell, safe_row
from helpers import SAMPLE

REPO = Path(__file__).resolve().parent.parent
RUN = SAMPLE / "2026-10-31"
FINDINGS = read_csv(RUN / "findings.csv")
FIXES = read_csv(RUN / "next_run_corrections.csv")
MEMO = (RUN / "audit_memo.md").read_text()


def usd(x):
    return f"-${-x:,.0f}" if x < 0 else f"${x:,.0f}"


class TestCorrections(unittest.TestCase):
    """Test 9, part one."""

    def test_corrections_turn_the_draft_into_5328(self):
        draft = sum(float(f["paid"]) for f in FINDINGS if f["status"] == "draft")
        change = sum(float(c["change"]) for c in FIXES)
        self.assertEqual(round(draft, 2), 22260.00)
        self.assertEqual(round(draft + change, 2), 5328.00)

    def test_corrections_tie_per_ae(self):
        after = defaultdict(float)
        right = defaultdict(float)
        for f in FINDINGS:
            if f["status"] == "draft":
                after[f["rep_id"]] += float(f["paid"])
                right[f["rep_id"]] += float(f["recomputed"])
        for c in FIXES:
            after[c["rep_id"]] += float(c["change"])
        for rep in right:
            self.assertAlmostEqual(after[rep], right[rep], places=2, msg=rep)

    def test_the_changes_the_scope_lists(self):
        got = {(c["action"], c["rep_id"], c["deal_id"], c["line_type"]) for c in FIXES}
        self.assertEqual(got, {
            ("ADD", "R-02", "D-201", "CLAWBACK"), ("ADD", "R-04", "D-202", "CLAWBACK"),
            ("ADD", "R-04", "D-307", "CLAWBACK"),                                   # three clawbacks
            ("REMOVE", "R-05", "D-308", "COLLECTION_50"), ("ADD", "R-03", "D-308", "COLLECTION_50"),  # Alex to Dana
            ("CHANGE", "R-01", "D-311", "COLLECTION_50"), ("CHANGE", "R-02", "D-311", "COLLECTION_50"),  # 60/60 to 50/50
            ("ADD", "R-02", "D-309", "BOOKING_50"),                                 # the booking half due now
        })

    def test_every_correction_names_a_plan_section(self):
        for c in FIXES:
            self.assertRegex(c["plan_sections"], r"^\d+\.\d+", c["deal_id"])

    def test_corrections_that_dont_tie_are_caught(self):
        findings = [{"status": "draft", "rep_id": "R-01", "paid": 100.0, "recomputed": 50.0}]
        self.assertTrue(memo.check_corrections(findings, [{"rep_id": "R-01", "change": -40.0}]))
        self.assertFalse(memo.check_corrections(findings, [{"rep_id": "R-01", "change": -50.0}]))


class TestMemo(unittest.TestCase):
    """Test 9, part two."""

    def test_marked_draft_at_the_top(self):
        self.assertTrue(MEMO.startswith("DRAFT"))

    def test_addressed_to_finance_and_the_committee_never_a_rep(self):
        to = next(l for l in MEMO.splitlines() if l.startswith("To:"))
        self.assertIn("VP Finance", to)
        self.assertIn("Compensation Committee", to)
        for name in ("Priya", "Marcus", "Dana", "Tom", "Alex"):
            self.assertNotIn(name, to)
        self.assertIn("NOT FOR DISTRIBUTION TO SALES STAFF", MEMO)

    def test_totals_equal_findings(self):
        def tot(keep):
            fs = [f for f in FINDINGS if keep(f)]
            return sum(float(f["paid"]) for f in fs), sum(float(f["recomputed"]) for f in fs)
        for keep in (lambda f: True, lambda f: f["status"] == "paid", lambda f: f["status"] == "draft"):
            p, r = tot(keep)
            self.assertIn(usd(p), MEMO)
            self.assertIn(usd(r), MEMO)
            self.assertIn(usd(p - r), MEMO)

    def test_each_error_row_equals_findings(self):
        net = defaultdict(float)
        for f in FINDINGS:
            if f["flag"] != "OK":
                net[f["deal_id"] or f"{f['rep_name']} accelerator"] += float(f["difference"])
        rows = {m.group(1): m.group(2) for m in re.finditer(r"^\| ([^|]+?) \| [^|]* \| (-?\$[\d,]+) \|", MEMO, re.M)}
        for item, amount in net.items():
            self.assertEqual(rows[item], usd(amount), item)
        self.assertEqual(sum(net.values()), 46622.0)

    def test_each_rep_row_equals_rep_summary(self):
        for r in read_csv(RUN / "rep_summary.csv"):
            line = next(l for l in MEMO.splitlines() if l.startswith(f"| {r['rep_name']} |") and "%" in l)
            for col in ("paid", "recomputed", "difference"):
                self.assertIn(usd(float(r[col])), line, f"{r['rep_name']} {col}")

    def test_each_correction_is_in_the_memo(self):
        for c in FIXES:
            line = next(l for l in MEMO.splitlines() if l.startswith(f"| {c['action']} |") and c["deal_id"] in l
                        and c["rep_name"] in l)
            self.assertIn(f"${abs(float(c['change'])):,.2f}", line)

    def test_names_every_exception_call_and_who_approved_it(self):
        for c in read_csv(SAMPLE / "approved_exceptions.csv"):
            line = next(l for l in MEMO.splitlines() if l.startswith(f"| {c['request_id']} |"))
            self.assertIn(c["approved_by"], line)
            self.assertIn(c["call"], line)

    def test_recovery_left_to_people(self):
        self.assertIn("plan 10.2", MEMO)
        self.assertIn("recommends nothing about deductions", MEMO)


class TestSafeCsv(unittest.TestCase):

    def test_formula_text_is_escaped_numbers_are_not(self):
        self.assertEqual(safe_cell("=1+1"), "'=1+1")
        self.assertEqual(safe_cell("@SUM(A1)"), "'@SUM(A1)")
        self.assertEqual(safe_cell("-16500.00"), "-16500.00")
        self.assertEqual(safe_row(["+x", "ok"]), ["'+x", "ok"])

    def test_no_output_cell_starts_like_a_formula(self):
        for path in RUN.glob("*.csv"):
            with open(path, newline="") as f:
                for row in csv.reader(f):
                    for cell in row:
                        if cell[:1] in ("=", "+", "@") or (cell.startswith("-") and not re.match(r"^-\d", cell)):
                            self.fail(f"{path.name}: {cell}")


class TestSavedSampleRun(unittest.TestCase):

    def test_saved_run_matches_a_fresh_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run([sys.executable, "-m", "commission_audit", "2026-10-31", "--approved",
                                str(SAMPLE / "approved_exceptions.csv"), "--out", tmp],
                               cwd=REPO, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            fresh = Path(tmp) / "2026-10-31"
            names = sorted(p.name for p in RUN.iterdir())
            self.assertEqual(names, sorted(p.name for p in fresh.iterdir()))
            self.assertEqual(len(names), 6)
            for name in names:
                with self.subTest(file=name):
                    self.assertEqual((fresh / name).read_text(), (RUN / name).read_text())


if __name__ == "__main__":
    unittest.main()
