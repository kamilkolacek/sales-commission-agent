"""Stage 2 tests: plan terms and the commission math.

    Test 2  plan_terms.csv matches comp_plan_fy2026.md; a mistyped rate stops the run
    Test 4  the plan defaults on all 31 deals match answer_key_deals.csv: deal type,
            credit shares, rate, booking date and both payout runs

These tests use the answer key's exception calls (tests/helpers.py) so the math
is tested on its own; test_review.py runs the same math on approved calls.
"""
import datetime as dt
import shutil
import tempfile
import unittest
from pathlib import Path

from commission_audit import calc
from helpers import answer_key_calls
from commission_audit.data import DATA_DIR, load_all, read_csv
from commission_audit.terms import TermsMismatch, check_terms, load_terms, plan_sections

REPO = Path(__file__).resolve().parent.parent
DATA = load_all()
TERMS = load_terms()
LINES = calc.apply_defaults(DATA, TERMS, answer_key_calls(DATA["requests"]))
BY_DEAL_REP = {(l["deal_id"], l["rep_id"]): l for l in LINES}


class TestPlanTerms(unittest.TestCase):
    """Test 2."""

    def test_every_term_matches_the_plan_text(self):
        checked = check_terms(TERMS)
        self.assertEqual(len(checked), 20)

    def test_plan_has_sections_1_to_10(self):
        sections = plan_sections()
        self.assertEqual(sorted({int(s.split(".")[0]) for s in sections}), list(range(1, 11)))
        self.assertIn("8% of ACV", sections["3.2"])

    def edited_terms(self, term, value):
        """A copy of plan_terms.csv with one value changed."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        rows = read_csv(DATA_DIR / "plan_terms.csv")
        lines = ["term,value,plan_section"]
        for r in rows:
            v = value if r["term"] == term else r["value"]
            lines.append(f"{r['term']},{v},{r['plan_section']}")
        path = Path(tmp) / "plan_terms.csv"
        path.write_text("\n".join(lines) + "\n")
        return load_terms(path)

    def test_mistyped_rate_stops_the_run(self):
        with self.assertRaises(TermsMismatch) as e:
            check_terms(self.edited_terms("rate_expansion", "0.09"))
        self.assertIn("rate_expansion", str(e.exception))

    def test_accelerator_band_typed_as_25_not_2_is_caught(self):
        """'25%' appears inside '125%' in section 7.3; the check must not be fooled."""
        with self.assertRaises(TermsMismatch):
            check_terms(self.edited_terms("accel_band1_extra", "0.25"))

    def test_wrong_day_count_and_spif_amount_are_caught(self):
        for term, value in (("clawback_days_past_due", "60"), ("spif_amount", "2500"),
                            ("spif_end", "2026-10-31"), ("early_renewal_days", "120")):
            with self.subTest(term=term), self.assertRaises(TermsMismatch):
                check_terms(self.edited_terms(term, value))

    def test_missing_term_is_caught(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        text = (DATA_DIR / "plan_terms.csv").read_text().splitlines()
        path = Path(tmp) / "plan_terms.csv"
        path.write_text("\n".join(l for l in text if not l.startswith("rate_renewal")) + "\n")
        with self.assertRaises(TermsMismatch):
            check_terms(load_terms(path))


class TestDealDefaults(unittest.TestCase):
    """Test 4: every deal against answer_key_deals.csv."""

    @classmethod
    def setUpClass(cls):
        cls.key = read_csv(DATA_DIR / "answer_key_deals.csv")

    def test_same_deal_rep_pairs(self):
        self.assertEqual(sorted(BY_DEAL_REP), sorted((k["deal_id"], k["rep_id"]) for k in self.key))
        self.assertEqual(len({l["deal_id"] for l in LINES}), 31)

    def test_every_field_matches(self):
        for k in self.key:
            got = BY_DEAL_REP[(k["deal_id"], k["rep_id"])]
            with self.subTest(deal=k["deal_id"], rep=k["rep_id"]):
                self.assertEqual(got["deal_type"], k["deal_type"])
                self.assertAlmostEqual(got["share"], float(k["share"]), places=4)
                self.assertAlmostEqual(got["credited_acv"], float(k["credited_acv"]), places=2)
                self.assertAlmostEqual(got["rate"], float(k["rate"]), places=4)
                self.assertAlmostEqual(got["commission"], float(k["commission"]), places=2)
                self.assertEqual(got["booking_date"].isoformat(), k["booking_date"])
                self.assertEqual(got["booking_half_run"].isoformat(), k["booking_half_run"])
                self.assertEqual(got["collection_half_run"].isoformat() if got["collection_half_run"] else "",
                                 k["collection_half_run"])

    def test_rule_codes_match(self):
        for k in self.key:
            got = BY_DEAL_REP[(k["deal_id"], k["rep_id"])]
            with self.subTest(deal=k["deal_id"]):
                self.assertEqual("|".join(r[0] for r in got["rules"]), k["plan_rules_applied"])

    def test_every_rule_names_a_plan_section(self):
        sections = plan_sections()
        for l in LINES:
            for code, sec, why in l["rules"]:
                self.assertIn(sec, sections, f"{l['deal_id']} {code}")
                self.assertTrue(why)


class TestHandCheckedAgainstCalc(unittest.TestCase):
    """The stage 1 paper examples (test 3) give the same answers through calc.py."""

    def test_d304_base_is_acv(self):
        self.assertEqual(BY_DEAL_REP[("D-304", "R-01")]["booking_half"], 6000.00)

    def test_d311_is_50_50(self):
        for rep in ("R-01", "R-02"):
            self.assertEqual(BY_DEAL_REP[("D-311", rep)]["booking_half"], 3600.00)

    def test_d306_half_rate(self):
        self.assertEqual(BY_DEAL_REP[("D-306", "R-03")]["rate"], 0.04)
        self.assertEqual(BY_DEAL_REP[("D-306", "R-03")]["booking_half"], 1200.00)

    def test_d302_on_contract_price_not_list(self):
        """$102,000 contract ACV, not the $120,000 list price billed: 102,000 x 8% / 2 = 4,080."""
        self.assertEqual(BY_DEAL_REP[("D-302", "R-02")]["booking_half"], 4080.00)


class TestExceptionCallsChangeDefaults(unittest.TestCase):
    """An allowed call overrides the default; a rejected or missing one doesn't."""

    def calls(self, deal_id, kind, call):
        req = next(r for r in DATA["requests"] if r["deal_id"] == deal_id)
        return {deal_id: [{"request_id": req["request_id"], "deal_id": deal_id,
                           "call": call, "request_type": kind}]}

    def line(self, calls, deal_id, rep_id):
        return next(l for l in calc.apply_defaults(DATA, TERMS, calls)
                    if l["deal_id"] == deal_id and l["rep_id"] == rep_id)

    def test_allowed_split_keeps_60_60(self):
        self.assertEqual(self.line(self.calls("D-311", "SPLIT", "allow"), "D-311", "R-01")["share"], 0.6)

    def test_allowed_booking_date_uses_close_date(self):
        l = self.line(self.calls("D-309", "BOOKING_DATE", "allow"), "D-309", "R-02")
        self.assertEqual(l["booking_date"], dt.date(2026, 9, 30))

    def test_no_calls_at_all_applies_every_default(self):
        self.assertEqual(self.line({}, "D-308", "R-03")["share"], 1.0)
        self.assertEqual(self.line({}, "D-315", "R-02")["deal_type"], "Expansion")

    def test_rejected_call_changes_nothing(self):
        self.assertEqual(self.line(self.calls("D-306", "DISCOUNT_APPROVAL", "reject"), "D-306", "R-03")["rate"], 0.04)


class TestNoAnswersInTheCode(unittest.TestCase):

    def test_package_never_reads_an_answer_key(self):
        for path in (REPO / "commission_audit").glob("*.py"):
            self.assertNotIn("answer_key", path.read_text(), f"{path.name} mentions an answer key")


if __name__ == "__main__":
    unittest.main()
