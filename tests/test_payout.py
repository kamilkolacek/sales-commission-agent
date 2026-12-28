"""Stage 4 tests: accelerators, timing, clawbacks and every payout line.

    Test 6  Q3 quota credit, attainment and accelerators match answer_key_reps.csv;
            only Alex Moreno earns an accelerator: $480 at 116% of his $150,000 ramp quota
    Test 7  clawbacks at Oct 31 are D-201 $16,500, D-202 $1,440 and D-307 $432; D-302 is
            the only clawback risk; no collection half is paid after a clawback
    Test 8  every payout line matches answer_key_lines.csv: $222,972 paid against $193,282
            in the four paid runs, and $22,260 drafted against $5,328 for Nov 15
"""
import csv
import datetime as dt
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from commission_audit import calc, payout, review
from commission_audit.data import DATA_DIR, load_all, read_csv
from commission_audit.terms import load_terms
from helpers import SAMPLE

REPO = Path(__file__).resolve().parent.parent
AUDIT_DATE = dt.date(2026, 10, 31)
DATA = load_all()
TERMS = load_terms()
APPROVED = review.load_approved(SAMPLE / "approved_exceptions.csv", DATA["requests"])
CREDIT = calc.apply_defaults(DATA, TERMS, APPROVED)
PLAN, CLAWBACKS, RISKS, QUOTAS = payout.plan_lines(CREDIT, DATA, TERMS, APPROVED, AUDIT_DATE)
FINDINGS = payout.compare(PLAN, DATA, CREDIT, AUDIT_DATE, TERMS, APPROVED, QUOTAS)


class TestWindow(unittest.TestCase):

    def test_window_is_jul_15_to_nov_15(self):
        self.assertEqual(payout.audit_window(DATA["statements"], AUDIT_DATE),
                         (dt.date(2026, 7, 15), dt.date(2026, 11, 15)))

    def test_clawbacks_checked_at_jun_30_to_oct_31(self):
        ends = payout.month_ends_in_window(dt.date(2026, 7, 15), dt.date(2026, 11, 15))
        self.assertEqual([d.isoformat() for d in ends],
                         ["2026-06-30", "2026-07-31", "2026-08-31", "2026-09-30", "2026-10-31"])

    def test_only_q3_is_fully_audited(self):
        self.assertEqual(payout.quarters_in_scope(dt.date(2026, 7, 15), AUDIT_DATE),
                         [(dt.date(2026, 7, 1), dt.date(2026, 9, 30))])


class TestQuotaAndAccelerators(unittest.TestCase):
    """Test 6."""

    def test_every_rep_matches_the_key(self):
        mine = {q["rep_id"]: q for q in QUOTAS}
        for k in read_csv(DATA_DIR / "answer_key_reps.csv"):
            q = mine[k["rep_id"]]
            with self.subTest(rep=k["rep_name"]):
                self.assertAlmostEqual(q["quota"], float(k["q3_quota"]), places=2)
                self.assertAlmostEqual(q["quota_credit"], float(k["q3_quota_credit"]), places=2)
                self.assertAlmostEqual(q["attainment"], float(k["attainment"]), places=4)
                self.assertAlmostEqual(q["accelerator"], float(k["q3_accelerator"]), places=2)

    def test_only_alex_earns_an_accelerator(self):
        earners = [(q["rep_name"], q["accelerator"]) for q in QUOTAS if q["accelerator"]]
        self.assertEqual(earners, [("Alex Moreno", 480.0)])
        alex = next(q for q in QUOTAS if q["rep_id"] == "R-05")
        self.assertEqual(alex["quota"], 150000.0)
        self.assertAlmostEqual(alex["attainment"], 1.16)

    def test_ramp_quota_rules(self):
        rep = {"annual_quota_acv": 1200000.0, "hire_date": dt.date(2026, 7, 2)}
        self.assertEqual(payout.quarterly_quota(rep, dt.date(2026, 7, 1), TERMS)[0], 0.0)       # hired mid-quarter
        self.assertEqual(payout.quarterly_quota(rep, dt.date(2026, 10, 1), TERMS)[0], 150000.0)  # first full quarter
        self.assertEqual(payout.quarterly_quota(rep, dt.date(2027, 1, 1), TERMS)[0], 300000.0)   # full quota after

    def test_payroll_attainment_as_paid(self):
        """Renewals, TCV and list price inflated payroll's view of attainment."""
        reps = {r["rep_id"]: r for r in payout.rep_summary(FINDINGS, QUOTAS, DATA, dt.date(2026, 9, 30))}
        self.assertAlmostEqual(reps["R-02"]["attainment_as_paid"], 1.30)
        self.assertAlmostEqual(reps["R-01"]["attainment_as_paid"], 1.18)
        self.assertAlmostEqual(reps["R-05"]["attainment_as_paid"], 0.74)

    def test_accelerators_paid_to_reps_below_quota(self):
        """$7,280 of accelerators went to three reps below quota: 2,160 + 4,200 + 920."""
        wrong = [f for f in FINDINGS if f["flag"] == "ACCELERATOR_CHANGE" and f["difference"] > 0]
        self.assertEqual(sorted(f["rep_name"] for f in wrong), ["Dana Ortiz", "Marcus Lee", "Priya Shah"])
        self.assertEqual(sum(f["difference"] for f in wrong), 7280.0)


class TestClawbacks(unittest.TestCase):
    """Test 7."""

    def test_three_clawbacks_at_oct_31(self):
        got = {(c["deal_id"], c["month_end"], c["amount"]) for c in CLAWBACKS}
        self.assertEqual(got, {("D-201", AUDIT_DATE, 16500.0), ("D-202", AUDIT_DATE, 1440.0),
                               ("D-307", AUDIT_DATE, 432.0)})

    def test_clawbacks_land_in_the_nov_15_run(self):
        lines = [l for l in PLAN if l["line_type"] == "CLAWBACK"]
        self.assertEqual({l["run_date"] for l in lines}, {dt.date(2026, 11, 15)})
        self.assertEqual(sum(l["amount"] for l in lines), -18372.0)

    def test_d302_is_the_only_risk(self):
        self.assertEqual([(r["deal_id"], r["days_past_due"]) for r in RISKS], [("D-302", 77)])

    def test_no_collection_half_after_a_clawback(self):
        for c in CLAWBACKS:
            late = [l for l in PLAN if l["deal_id"] == c["deal_id"] and l["line_type"] == "COLLECTION_50"
                    and l["run_date"] >= c["run_date"]]
            self.assertEqual(late, [], c["deal_id"])

    def test_approved_waiver_stops_a_clawback(self):
        waived = dict(APPROVED)
        waived["D-202"] = [{"request_id": "EX-09", "deal_id": "D-202", "request_type": "CLAWBACK_WAIVER",
                            "call": "allow", "approved_by": "Lee Committee"}]
        _, cbs, _, _ = payout.plan_lines(calc.apply_defaults(DATA, TERMS, waived), DATA, TERMS, waived, AUDIT_DATE)
        self.assertNotIn("D-202", [c["deal_id"] for c in cbs])


class TestEveryLine(unittest.TestCase):
    """Test 8."""

    def test_every_line_matches_the_key(self):
        key = read_csv(DATA_DIR / "answer_key_lines.csv")
        mine = {(f["run_date"].isoformat(), f["rep_id"], f["deal_id"], f["line_type"]): f for f in FINDINGS}
        self.assertEqual(sorted(mine), sorted((k["run_date"], k["rep_id"], k["deal_id"], k["line_type"]) for k in key))
        for k in key:
            f = mine[(k["run_date"], k["rep_id"], k["deal_id"], k["line_type"])]
            with self.subTest(line=(k["run_date"], k["rep_id"], k["deal_id"], k["line_type"])):
                self.assertAlmostEqual(f["paid"], float(k["paid"]), places=2)
                self.assertAlmostEqual(f["recomputed"], float(k["right"]), places=2)
                self.assertEqual(f["status"], k["status"])

    def test_totals(self):
        t = payout.totals(FINDINGS)
        self.assertEqual((t["paid_runs"]["paid"], t["paid_runs"]["recomputed"]), (222972.0, 193282.0))
        self.assertEqual((t["draft"]["paid"], t["draft"]["recomputed"]), (22260.0, 5328.0))
        self.assertEqual(t["all"]["net_over"], 46622.0)
        self.assertEqual((t["paid_runs"]["over"], t["paid_runs"]["under"]), (32090.0, 2400.0))

    def test_every_rep_total_matches_the_key(self):
        reps = {r["rep_id"]: r for r in payout.rep_summary(FINDINGS, QUOTAS, DATA, dt.date(2026, 9, 30))}
        for k in read_csv(DATA_DIR / "answer_key_reps.csv"):
            with self.subTest(rep=k["rep_name"]):
                self.assertAlmostEqual(reps[k["rep_id"]]["paid"], float(k["paid_jul15_to_nov15"]), places=2)
                self.assertAlmostEqual(reps[k["rep_id"]]["recomputed"], float(k["right_jul15_to_nov15"]), places=2)

    def test_every_finding_names_a_plan_rule(self):
        for f in FINDINGS:
            if f["flag"] != "OK":
                with self.subTest(line=(f["run_date"], f["rep_id"], f["deal_id"], f["line_type"])):
                    self.assertIn("plan ", f["plan_rules"])

    def test_flags(self):
        flags = {(f["deal_id"] or f["rep_id"], f["run_date"].isoformat()): f["flag"] for f in FINDINGS if f["flag"] != "OK"}
        self.assertEqual(flags[("D-201", "2026-11-15")], "MISSING_CLAWBACK")
        self.assertEqual(flags[("D-309", "2026-10-15")], "TIMING")
        self.assertEqual(flags[("D-309", "2026-11-15")], "TIMING")
        self.assertEqual(flags[("D-308", "2026-09-15")], "CREDIT_MISMATCH")
        self.assertEqual(flags[("D-304", "2026-10-15")], "OVERPAID")
        self.assertIn("TCV 300,000", next(f["plan_rules"] for f in FINDINGS if f["deal_id"] == "D-304" and f["flag"] != "OK"))
        self.assertIn("list ACV 120,000", next(f["plan_rules"] for f in FINDINGS if f["deal_id"] == "D-302" and f["flag"] != "OK"))

    def test_threshold_hides_differences_under_a_dollar(self):
        self.assertTrue(all(abs(f["difference"]) > 1 for f in FINDINGS if f["flag"] != "OK"))
        self.assertTrue(all(abs(f["difference"]) <= 1 for f in FINDINGS if f["flag"] == "OK"))


class TestReviewQueue(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.items = review.finding_items(FINDINGS, DATA["statements"], RISKS, DATA["customers"], DATA["deals"])

    def test_flags_in_the_spec(self):
        self.assertEqual({i["flag"] for i in self.items},
                         {"MISSING_CLAWBACK", "TIMING", "CREDIT_MISMATCH", "ACCELERATOR_CHANGE", "OVERPAID",
                          "CLAWBACK_RISK"})

    def test_largest_item_first(self):
        q = review.sort_queue(self.items)
        self.assertEqual((q[0]["flag"], q[0]["item"], q[0]["dollar_effect"]), ("MISSING_CLAWBACK", "D-201", 16500.0))

    def test_clawback_risk_names_summit(self):
        risk = next(i for i in self.items if i["flag"] == "CLAWBACK_RISK")
        self.assertIn("Summit Airlines", risk["detail"])
        self.assertEqual(risk["dollar_effect"], 9600.0)


class TestCommandLine(unittest.TestCase):

    def test_full_run_writes_every_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run([sys.executable, "-m", "commission_audit", "2026-10-31", "--approved",
                                str(SAMPLE / "approved_exceptions.csv"), "--out", tmp],
                               cwd=REPO, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            out = Path(tmp) / "2026-10-31"
            for name in ("findings.csv", "rep_summary.csv", "review_queue.csv", "tieout.md"):
                self.assertTrue((out / name).exists(), name)
            self.assertIn("net over 46,622.00", (out / "tieout.md").read_text())

    def test_mistyped_term_stops_the_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            shutil.copytree(DATA_DIR, data)
            p = data / "plan_terms.csv"
            p.write_text(p.read_text().replace("rate_new_logo,0.10", "rate_new_logo,0.12"))
            r = subprocess.run([sys.executable, "-m", "commission_audit", "2026-10-31", "--data", str(data),
                                "--out", tmp], cwd=REPO, capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertIn("TERMS_MISMATCH", r.stderr)
            self.assertFalse((Path(tmp) / "2026-10-31" / "findings.csv").exists())


if __name__ == "__main__":
    unittest.main()
