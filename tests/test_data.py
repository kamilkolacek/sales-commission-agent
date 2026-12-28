"""Stage 1 tests: the sample data loads and ties out.

Run with:  python3 -m unittest discover tests -v

The scope numbers its tests 1 to 9. Stage 1 covers:
    Test 1  every file loads; statement lines tie to deals, deals to customers
            and AEs, first invoices to the invoice files; statements add up to
            the payroll register except Dana's Oct 15 run (UNSUPPORTED_PAYMENT)
    Test 3  hand-checked examples you can follow on paper
"""
import csv
import datetime as dt
import shutil
import tempfile
import unittest
from pathlib import Path

from commission_audit import tieout
from commission_audit.data import (DATA_DIR, invoice_status, invoices_under_contract, load_all,
                                   load_customers, load_invoices, money)

AUDIT_DATE = dt.date(2026, 10, 31)
DATA = load_all()


class TestLoading(unittest.TestCase):
    """Test 1, part one: every file loads with the rows the scope describes."""

    def test_row_counts(self):
        self.assertEqual(len(DATA["deals"]), 31)
        self.assertEqual(len(DATA["reps"]), 5)
        self.assertEqual(len(DATA["statements"]), 54)
        self.assertEqual(len(DATA["register"]), 21)
        self.assertEqual(len(DATA["requests"]), 10)

    def test_customers_merge_dso_and_new_logos(self):
        customers = load_customers()
        self.assertEqual(len(customers), 25)            # 20 DSO + 5 new logos
        self.assertEqual(customers["C-1001"]["parent_customer_id"], "")
        self.assertEqual(customers["C-1022"]["parent_customer_id"], "C-1018")  # Horizon's podcast affiliate

    def test_invoices_merge_three_files(self):
        invoices = load_invoices()
        self.assertEqual(len(invoices), 210 + 50 + 5)
        self.assertIsNone(invoices["INV-1006-202607"]["paid_date"])       # open in AR aging
        self.assertEqual(invoices["INV-1022-202609"]["paid_date"], dt.date(2026, 9, 29))

    def test_five_runs_four_paid_one_draft(self):
        runs = sorted({(s["run_date"], s["status"]) for s in DATA["statements"]})
        self.assertEqual([r[0].isoformat() for r in runs],
                         ["2026-07-15", "2026-08-15", "2026-09-15", "2026-10-15", "2026-11-15"])
        self.assertEqual([r[1] for r in runs], ["paid"] * 4 + ["draft"])


class TestTieOut(unittest.TestCase):
    """Test 1, part two: the tie-out checks on the real sample data."""

    def setUp(self):
        self.results, self.flags, self.ok = tieout.run_checks(DATA, AUDIT_DATE)
        self.by_name = {r["check"]: r for r in self.results}

    def test_run_is_allowed_to_continue(self):
        self.assertTrue(self.ok)

    def test_every_link_ties(self):
        for name in ("Every input file loads", "Every statement line ties to a deal and an AE",
                     "Every deal ties to a customer and an AE", "Every first invoice ties to the invoice files",
                     "Every exception request ties to a deal"):
            with self.subTest(check=name):
                self.assertEqual(self.by_name[name]["status"], "PASS")

    def test_d319_has_no_first_invoice_because_it_starts_in_2027(self):
        self.assertIn("D-319", self.by_name["Every first invoice ties to the invoice files"]["detail"])

    def test_only_dana_oct_15_is_off_by_750(self):
        diffs = {k: money(reg - stmt) for k, (stmt, reg) in tieout.register_differences(DATA).items()
                 if money(reg - stmt)}
        self.assertEqual(diffs, {(dt.date(2026, 10, 15), "R-03"): 750.0})

    def test_dana_750_is_flagged_not_failed(self):
        self.assertEqual(self.by_name["Statements add up to the payroll register"]["status"], "FLAG")
        self.assertEqual(len(self.flags), 1)
        f = self.flags[0]
        self.assertEqual((f["flag"], f["rep_id"], f["amount"]), ("UNSUPPORTED_PAYMENT", "R-03", 750.0))
        self.assertIn("per email", f["detail"])

    def test_tieout_md_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = tieout.write_tieout(self.results, tmp, AUDIT_DATE)
            text = path.read_text()
        self.assertIn("| Statements add up to the payroll register | FLAG |", text)
        self.assertIn("750.00 unsupported", text)


class TestTieOutCatchesBrokenData(unittest.TestCase):
    """Test 1, part three: break a copy of the data and the tie-out must FAIL."""

    def broken_copy(self, filename, edit):
        """Copy data/ to a temp folder, apply edit(rows) to one CSV, load it."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        shutil.copytree(DATA_DIR, tmp, dirs_exist_ok=True)
        path = Path(tmp) / filename
        with open(path, newline="") as f:
            rows = list(csv.DictReader(f))
        fields = list(rows[0].keys())
        rows = edit(rows)
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
        data = load_all(tmp)
        return tieout.run_checks(data, AUDIT_DATE, tmp)

    def test_statement_line_for_unknown_deal_fails(self):
        def edit(rows):
            rows[0]["deal_id"] = "D-999"
            return rows
        results, _, ok = self.broken_copy("commission_statements.csv", edit)
        self.assertFalse(ok)

    def test_register_lower_than_statements_fails(self):
        def edit(rows):
            rows[0]["total_paid"] = "100.00"
            return rows
        results, _, ok = self.broken_copy("payroll_register.csv", edit)
        self.assertFalse(ok)

    def test_first_invoice_for_wrong_customer_fails(self):
        def edit(rows):
            rows[0]["first_invoice_id"] = "INV-1001-202606"   # Brightline's, not Horizon's
            return rows
        results, _, ok = self.broken_copy("bookings_crm.csv", edit)
        self.assertFalse(ok)


class TestInvoiceAging(unittest.TestCase):
    """The ages the clawback rule (plan 9.1) will use in stage 4."""

    def oldest_open(self, deal_id, month_end):
        deal = DATA["deals"][deal_id]
        ages = [invoice_status(inv, month_end)[1]
                for _, inv in invoices_under_contract(deal, DATA["invoices"])
                if invoice_status(inv, month_end)[0] == "open"]
        return max(ages, default=0)

    def test_horizon_june_invoice_107_days_past_due_at_oct_31(self):
        self.assertEqual(self.oldest_open("D-201", AUDIT_DATE), 107)
        self.assertEqual(self.oldest_open("D-201", dt.date(2026, 9, 30)), 76)   # under 90 at Sep 30

    def test_summit_airlines_77_days_is_risk_not_clawback(self):
        self.assertEqual(self.oldest_open("D-302", AUDIT_DATE), 77)

    def test_not_issued_and_paid(self):
        inv = DATA["invoices"]["INV-1022-202609"]
        self.assertEqual(invoice_status(inv, dt.date(2026, 8, 31)), ("not issued", 0))
        self.assertEqual(invoice_status(inv, dt.date(2026, 9, 30)), ("paid", 0))


# ---------------------------------------------------------------------------
# Test 3: hand-checked examples you can follow on paper.
#
# These small functions are the plan's words turned into arithmetic, written
# out so you can check each one with a calculator. Stage 2's calc.py must
# give the same answers; test_calc.py checks that.
# ---------------------------------------------------------------------------

def commission(acv, rate):
    """Plan 3.1-3.3: commission = ACV x rate."""
    return money(acv * rate)


def half(amount):
    """Plan 8.2: half of the commission is paid in the run after booking."""
    return money(amount * 0.50)


def marginal_accelerator(quota, credit):
    """Plan 7.3: +2% on credit from 100% to 125% of quota, +4% on credit above 125%."""
    band1 = max(0, min(credit, 1.25 * quota) - quota)
    band2 = max(0, credit - 1.25 * quota)
    return money(band1 * 0.02 + band2 * 0.04)


class TestHandChecked(unittest.TestCase):

    def paid(self, line_id):
        return next(s["amount"] for s in DATA["statements"] if s["line_id"] == line_id)

    def test_d304_on_acv_not_tcv(self):
        """D-304: $150,000 first-year ACV, $300,000 two-year TCV, expansion 8%.
        Right:  150,000 x 8% = 12,000; booking half = 6,000.
        Paid:   300,000 x 8% = 24,000; booking half = 12,000 (line L-034). Over by 6,000."""
        d = DATA["deals"]["D-304"]
        self.assertEqual((d["acv"], d["tcv"]), (150000.0, 300000.0))
        self.assertEqual(half(commission(d["acv"], 0.08)), 6000.00)
        self.assertEqual(self.paid("L-034"), half(commission(d["tcv"], 0.08)))
        self.assertEqual(money(self.paid("L-034") - half(commission(d["acv"], 0.08))), 6000.00)

    def test_d311_cut_to_50_50(self):
        """D-311: CRM split 60/60 = 120%, so plan 4.3 divides equally.
        Right:  180,000 x 50% = 90,000 each; x 8% = 7,200; booking half 3,600 each.
        Paid:   108,000 each (60%), booking half 4,320 each (L-020, L-024). Over 720 each."""
        d = DATA["deals"]["D-311"]
        self.assertEqual(d["rep_split_pct"] + d["split_rep_pct"], 120)
        each = d["acv"] * 0.50
        self.assertEqual(half(commission(each, 0.08)), 3600.00)
        for line in ("L-020", "L-024"):
            self.assertEqual(money(self.paid(line) - half(commission(each, 0.08))), 720.00)

    def test_d306_at_half_rate(self):
        """D-306: 33% off list with no Deal Desk ticket, so plan 3.4 halves 8% to 4%.
        Right:  60,000 x 4% = 2,400; booking half 1,200.
        Paid:   60,000 x 8% = 4,800; booking half 2,400 (L-026). Over 1,200."""
        d = DATA["deals"]["D-306"]
        self.assertGreater(d["discount_pct"], 0.25)
        self.assertEqual(d["deal_desk_ticket"], "")
        self.assertEqual(half(commission(d["acv"], 0.08 * 0.50)), 1200.00)
        self.assertEqual(money(self.paid("L-026") - half(commission(d["acv"], 0.04))), 1200.00)

    def test_accelerator_crossing_both_bands(self):
        """Made-up numbers: quota 100,000, quota credit 140,000.
        100,000 to 125,000:  25,000 x 2% = 500
        125,000 to 140,000:  15,000 x 4% = 600
        Accelerator = 1,100 (not 40,000 x 4% = 1,600, because it's marginal)."""
        self.assertEqual(marginal_accelerator(100000, 140000), 1100.00)
        self.assertEqual(marginal_accelerator(100000, 120000), 400.00)   # band 1 only
        self.assertEqual(marginal_accelerator(100000, 90000), 0.00)      # below quota

    def test_alex_ramp_quota_accelerator(self):
        """Alex Moreno, hired Jul 1, 2026: Q3 is his first full quarter, so plan 7.2 gives
        a ramp quota of 1,200,000 / 4 x 50% = 150,000. His Q3 credit is 90,000 (D-314)
        + 84,000 (D-318) = 174,000 = 116%. Accelerator = 24,000 x 2% = 480."""
        quota = 1200000 / 4 * 0.50
        self.assertEqual(quota, 150000)
        self.assertEqual(marginal_accelerator(quota, 90000 + 84000), 480.00)


if __name__ == "__main__":
    unittest.main()
