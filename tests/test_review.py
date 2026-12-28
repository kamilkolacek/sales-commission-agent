"""Stage 3 tests: Claude Code's exception calls and the approve step.

    Test 5  the saved calls match the answer key 10 of 10, including all eight rejections

Plus: Claude can't change a deal, an amount or a date, or add or drop a request;
approvals record who approved and are logged; an unapproved request changes nothing.
The saved calls in examples/sample-run/ mean these tests never call Claude.
"""
import csv
import datetime as dt
import shutil
import tempfile
import unittest
from pathlib import Path

from commission_audit import calc, review
from commission_audit.data import DATA_DIR, load_all, read_csv
from commission_audit.terms import load_terms
from helpers import SAMPLE, answer_key_calls

DATA = load_all()
TERMS = load_terms()
CALLS_FILE = SAMPLE / "exception_calls.csv"
APPROVED_FILE = SAMPLE / "approved_exceptions.csv"


class TestClaudeCalls(unittest.TestCase):
    """Test 5."""

    @classmethod
    def setUpClass(cls):
        cls.calls = {c["request_id"]: c for c in read_csv(CALLS_FILE)}
        cls.key = {k["request_id"]: k for k in read_csv(DATA_DIR / "answer_key_exceptions.csv")}

    def test_ten_of_ten_calls_match(self):
        right = sum(self.calls[r]["call"] == k["call"] for r, k in self.key.items())
        self.assertEqual(right, 10)

    def test_all_eight_rejections(self):
        rejects = sorted(r for r, c in self.calls.items() if c["call"] == "reject")
        self.assertEqual(rejects, sorted(r for r, k in self.key.items() if k["call"] == "reject"))
        self.assertEqual(len(rejects), 8)

    def test_same_plan_section_as_the_key(self):
        for r, k in self.key.items():
            with self.subTest(request=r):
                self.assertEqual(self.calls[r]["plan_section"], k["plan_section"])

    def test_every_reason_quotes_its_section(self):
        for r, c in self.calls.items():
            with self.subTest(request=r):
                self.assertIn(f"Plan {c['plan_section']}", c["reason"])
                self.assertIn('"', c["reason"])

    def test_saved_calls_pass_the_checks(self):
        self.assertEqual(review.check_calls(list(self.calls.values()), DATA["requests"]), [])


class TestApproveStep(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.approved = self.tmp / "approved_exceptions.csv"

    def edited_calls(self, edit):
        rows = read_csv(CALLS_FILE)
        rows = edit(rows)
        path = self.tmp / "exception_calls.csv"
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=review.CLAUDE_COLUMNS)
            w.writeheader()
            w.writerows(rows)
        return path

    def test_approve_records_who_when_and_why(self):
        n = review.approve(CALLS_FILE, DATA["requests"], "Pat Reviewer", "checked against the plan",
                           self.approved, now=dt.datetime(2026, 12, 1, 9, 0))
        self.assertEqual(n, 10)
        rows = read_csv(self.approved)
        self.assertTrue(all(r["approved_by"] == "Pat Reviewer" for r in rows))
        self.assertTrue(all(r["approved_at"] == "2026-12-01 09:00:00" for r in rows))
        log = read_csv(review.approval_log_path(self.approved))
        self.assertEqual(len(log), 10)
        self.assertEqual({l["action"] for l in log}, {"new"})

    def test_log_is_added_to_and_records_a_changed_call(self):
        review.approve(CALLS_FILE, DATA["requests"], "Pat Reviewer", "", self.approved)

        def flip(rows):
            rows[2]["call"] = "allow"          # EX-03: a reviewer overrules Claude
            return rows
        review.approve(self.edited_calls(flip), DATA["requests"], "Lee Committee", "VP Sales signed form",
                       self.approved)
        log = read_csv(review.approval_log_path(self.approved))
        self.assertEqual(len(log), 20)
        changed = [l for l in log if l["action"] == "changed"]
        self.assertEqual([(l["request_id"], l["previous_call"], l["call"]) for l in changed],
                         [("EX-03", "reject", "allow")])

    def test_blank_approver_is_refused(self):
        with self.assertRaises(ValueError):
            review.approve(CALLS_FILE, DATA["requests"], "  ", "", self.approved)
        self.assertFalse(self.approved.exists())

    def test_claude_cannot_change_a_deal_amount_or_date(self):
        edits = {
            "deal": lambda rows: [dict(r, deal_id="D-999") if r["request_id"] == "EX-01" else r for r in rows],
            "amount": lambda rows: [dict(r, requested_treatment="Pay $5,000 SPIF") if r["request_id"] == "EX-06"
                                    else r for r in rows],
            "date": lambda rows: [dict(r, requested_treatment="Book in Q3 on Sep 1") if r["request_id"] == "EX-05"
                                  else r for r in rows],
            "type": lambda rows: [dict(r, request_type="SPIF_CLAIM") if r["request_id"] == "EX-02" else r
                                  for r in rows],
        }
        for name, edit in edits.items():
            with self.subTest(change=name), self.assertRaises(ValueError):
                review.approve(self.edited_calls(edit), DATA["requests"], "Pat", "", self.approved)
        self.assertFalse(self.approved.exists())

    def test_claude_cannot_add_or_drop_a_request(self):
        def drop(rows):
            return rows[:-1]

        def add(rows):
            return rows + [dict(rows[0], request_id="EX-11")]
        for edit in (drop, add):
            with self.subTest(edit=edit.__name__), self.assertRaises(ValueError):
                review.approve(self.edited_calls(edit), DATA["requests"], "Pat", "", self.approved)

    def test_bad_call_rating_or_section_is_refused(self):
        for col, value in (("call", "maybe"), ("rating", "certain"), ("plan_section", "11.1"), ("reason", " ")):
            def edit(rows, col=col, value=value):
                rows[0][col] = value
                return rows
            with self.subTest(column=col), self.assertRaises(ValueError):
                review.approve(self.edited_calls(edit), DATA["requests"], "Pat", "", self.approved)

    def test_formula_in_a_reason_is_escaped(self):
        def edit(rows):
            rows[0]["reason"] = '=HYPERLINK("http://example.invalid")'
            return rows
        review.approve(self.edited_calls(edit), DATA["requests"], "Pat", "", self.approved)
        text = self.approved.read_text()
        self.assertIn("'=HYPERLINK", text)


class TestOnlyApprovedCallsCount(unittest.TestCase):

    def line(self, calls, deal_id, rep_id):
        return next(l for l in calc.apply_defaults(DATA, TERMS, calls)
                    if l["deal_id"] == deal_id and l["rep_id"] == rep_id)

    def test_approved_sample_gives_the_same_math_as_the_answer_key(self):
        approved = review.load_approved(APPROVED_FILE, DATA["requests"])
        a = calc.apply_defaults(DATA, TERMS, approved)
        b = calc.apply_defaults(DATA, TERMS, answer_key_calls(DATA["requests"]))
        strip = lambda ls: [{k: v for k, v in l.items()} for l in ls]
        self.assertEqual(strip(a), strip(b))

    def test_unapproved_allow_changes_nothing(self):
        """Claude allows EX-03 (60/60) but nobody approves it: the 50/50 default stands."""
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        rows = read_csv(APPROVED_FILE)
        for r in rows:
            if r["request_id"] == "EX-03":
                r["call"], r["approved_by"] = "allow", ""
        path = tmp / "approved_exceptions.csv"
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=review.APPROVED_COLUMNS)
            w.writeheader()
            w.writerows(rows)
        approved = review.load_approved(path, DATA["requests"])
        self.assertNotIn("D-311", approved)
        self.assertEqual(self.line(approved, "D-311", "R-01")["share"], 0.5)

    def test_approved_allow_does_change_the_default(self):
        approved = {"D-311": [{"request_id": "EX-03", "deal_id": "D-311", "request_type": "SPLIT",
                               "call": "allow", "approved_by": "Lee Committee"}]}
        self.assertEqual(self.line(approved, "D-311", "R-01")["share"], 0.6)

    def test_missing_approved_file_means_no_calls(self):
        self.assertEqual(review.load_approved(Path("no/such/file.csv")), {})

    def test_row_edited_after_approval_is_ignored(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        rows = read_csv(APPROVED_FILE)
        rows[0]["deal_id"] = "D-311"            # someone moved an approved call to another deal
        path = tmp / "approved_exceptions.csv"
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=review.APPROVED_COLUMNS)
            w.writeheader()
            w.writerows(rows)
        approved = review.load_approved(path, DATA["requests"])
        self.assertNotIn("EX-01", [c["request_id"] for cs in approved.values() for c in cs])


class TestReviewQueueExceptions(unittest.TestCase):

    def test_every_rejection_and_the_medium_call_are_queued(self):
        approved = review.load_approved(APPROVED_FILE, DATA["requests"])
        items = review.exception_items(DATA["requests"], approved)
        self.assertEqual(sorted(i["item"] for i in items),
                         ["EX-01", "EX-02", "EX-03", "EX-04", "EX-05", "EX-08", "EX-09", "EX-10"])
        self.assertIn("rated medium", next(i["detail"] for i in items if i["item"] == "EX-01"))

    def test_no_approved_calls_queues_all_ten(self):
        self.assertEqual(len(review.exception_items(DATA["requests"], {})), 10)


if __name__ == "__main__":
    unittest.main()


class TestWhatTheJudgmentIsWorth(unittest.TestCase):

    def test_granting_every_request_still_overpays_10860(self):
        """The plan's rules with every manager request allowed: 209,470, still 10,860 over the plan's 198,610."""
        from commission_audit import payout
        everything = {}
        for r in DATA["requests"]:
            everything.setdefault(r["deal_id"], []).append(dict(r, call="allow", approved_by="test"))
        audit = dt.date(2026, 10, 31)
        credit = calc.apply_defaults(DATA, TERMS, everything)
        plan, _, _, quotas = payout.plan_lines(credit, DATA, TERMS, everything, audit)
        findings = payout.compare(plan, DATA, credit, audit, TERMS, everything, quotas)
        self.assertEqual(payout.totals(findings)["all"]["recomputed"], 209470.0)
