"""Stage 1: load the sample data.

Everything here returns plain dicts and lists, so you can print them and see
exactly what the agent works with. No commission math happens in this file.

What comes out:

    customers   {"C-1001": {"customer_name": ..., "account_owner": "Priya Shah",
                            "parent_customer_id": ""}, ...}
                the DSO customer master plus the five new logos in one table

    invoices    {"INV-1001-202607": {"customer_id": "C-1001", "invoice_date": date,
                                     "due_date": date, "amount": 151000.0,
                                     "paid_date": date or None}, ...}
                payment history (paid), AR aging at Oct 31 (open) and the
                new-logo invoices (paid or open) in one table

    deals, reps, statements, register   the sales-side files, numbers as floats

Why invoices need care: the DSO files bill each customer once a month, not
per contract. So "the first invoice under the contract" is the first monthly
invoice on or after the deal's start (bookings_crm.csv names it), and
"invoices under the contract" are that customer's invoices from then on.
"""
import csv
import datetime as dt
from pathlib import Path

# The data/ folder that ships with the repo.
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Every input file the agent reads. The answer keys are for scoring only.
INPUT_FILES = [
    "comp_plan_fy2026.md", "plan_terms.csv", "reps.csv", "bookings_crm.csv",
    "customer_master.csv", "new_customers.csv", "payment_history.csv", "ar_aging.csv",
    "new_logo_invoices.csv", "disputes.csv", "comp_exceptions_requested.csv",
    "commission_statements.csv", "payroll_register.csv",
]


def read_csv(path):
    """Read any CSV file into a list of dicts, one dict per row."""
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def day(text):
    """'2026-10-31' -> date(2026, 10, 31); blank -> None."""
    return dt.date.fromisoformat(text) if text else None


def money(x):
    """Round to the cent (the tiny nudge stops 0.125 rounding down on some machines)."""
    return round(x + 1e-9, 2) if x >= 0 else -round(-x + 1e-9, 2)


def load_customers(data_dir=DATA_DIR):
    """Customer master (DSO agent) + new_customers.csv, keyed by customer_id.

    DSO customers have no parent column, so they get parent_customer_id "".
    Stops with an error if a customer id appears in both files.
    """
    out = {}
    for name in ("customer_master.csv", "new_customers.csv"):
        for r in read_csv(Path(data_dir) / name):
            if r["customer_id"] in out:
                raise ValueError(f"{name}: customer {r['customer_id']} appears twice")
            r.setdefault("parent_customer_id", "")
            out[r["customer_id"]] = r
    return out


def load_invoices(data_dir=DATA_DIR):
    """One table of every invoice, keyed by invoice_id.

    paid_date is the date it was paid in full, or None if still open at the
    AR aging date (Oct 31, 2026). Stops if an invoice appears in two files.
    """
    out = {}

    def add(r, source, amount_col, paid):
        if r["invoice_id"] in out:
            raise ValueError(f"{source}: invoice {r['invoice_id']} appears twice")
        out[r["invoice_id"]] = {
            "customer_id": r["customer_id"],
            "invoice_date": day(r["invoice_date"]),
            "due_date": day(r["due_date"]),
            "amount": float(r[amount_col]),
            "paid_date": paid,
            "source": source,
        }

    for r in read_csv(Path(data_dir) / "payment_history.csv"):
        add(r, "payment_history.csv", "invoice_amount", day(r["paid_date"]))
    for r in read_csv(Path(data_dir) / "ar_aging.csv"):
        add(r, "ar_aging.csv", "original_amount", None)
    for r in read_csv(Path(data_dir) / "new_logo_invoices.csv"):
        add(r, "new_logo_invoices.csv", "invoice_amount", day(r["paid_date"]))
    return out


def invoice_status(invoice, month_end):
    """Where an invoice stood at a month-end.

    Returns (status, days_past_due):
        ("not issued", 0)   invoiced after the month-end
        ("paid", 0)         paid in full on or before the month-end
        ("open", n)         issued and unpaid; n days past the due date (0 if not yet due)
    """
    if invoice["invoice_date"] > month_end:
        return "not issued", 0
    if invoice["paid_date"] and invoice["paid_date"] <= month_end:
        return "paid", 0
    return "open", max(0, (month_end - invoice["due_date"]).days)


def load_deals(data_dir=DATA_DIR):
    """bookings_crm.csv keyed by deal_id, with dates and amounts converted."""
    out = {}
    for r in read_csv(Path(data_dir) / "bookings_crm.csv"):
        for k in ("close_date", "signature_date", "start_date"):
            r[k] = day(r[k])
        for k in ("list_acv", "acv", "tcv", "discount_pct"):
            r[k] = float(r[k])
        r["term_months"] = int(r["term_months"])
        r["rep_split_pct"] = float(r["rep_split_pct"])
        r["split_rep_pct"] = float(r["split_rep_pct"]) if r["split_rep_pct"] else 0.0
        if r["deal_id"] in out:
            raise ValueError(f"bookings_crm.csv: deal {r['deal_id']} appears twice")
        out[r["deal_id"]] = r
    return out


def load_reps(data_dir=DATA_DIR):
    """reps.csv keyed by rep_id."""
    out = {}
    for r in read_csv(Path(data_dir) / "reps.csv"):
        r["hire_date"] = day(r["hire_date"])
        r["termination_date"] = day(r["termination_date"])
        r["annual_quota_acv"] = float(r["annual_quota_acv"])
        out[r["rep_id"]] = r
    return out


def load_statements(data_dir=DATA_DIR):
    """commission_statements.csv: every payout line payroll paid or drafted."""
    out = []
    for r in read_csv(Path(data_dir) / "commission_statements.csv"):
        r["run_date"] = day(r["run_date"])
        r["amount"] = float(r["amount"])
        r["credited_acv"] = float(r["credited_acv"]) if r["credited_acv"] else None
        r["rate"] = float(r["rate"]) if r["rate"] else None
        out.append(r)
    return out


def load_register(data_dir=DATA_DIR):
    """payroll_register.csv: payroll's total per rep per run."""
    out = []
    for r in read_csv(Path(data_dir) / "payroll_register.csv"):
        r["run_date"] = day(r["run_date"])
        r["total_paid"] = float(r["total_paid"])
        out.append(r)
    return out


def load_requests(data_dir=DATA_DIR):
    """comp_exceptions_requested.csv: the sales managers' exception requests."""
    return read_csv(Path(data_dir) / "comp_exceptions_requested.csv")


def load_all(data_dir=DATA_DIR):
    """Everything the agent needs, in one dict."""
    return {
        "customers": load_customers(data_dir),
        "invoices": load_invoices(data_dir),
        "deals": load_deals(data_dir),
        "reps": load_reps(data_dir),
        "statements": load_statements(data_dir),
        "register": load_register(data_dir),
        "requests": load_requests(data_dir),
        "disputes": read_csv(Path(data_dir) / "disputes.csv"),
    }


def invoices_under_contract(deal, invoices):
    """The customer's invoices from the deal's first invoice on, oldest first.

    The DSO files bill per customer, not per contract, so this is the closest
    stand-in for "every invoice under the contract" (plan 9.1).
    """
    first = invoices.get(deal["first_invoice_id"])
    if not first:
        return []
    mine = [(k, v) for k, v in invoices.items()
            if v["customer_id"] == deal["customer_id"] and v["invoice_date"] >= first["invoice_date"]]
    return sorted(mine, key=lambda kv: kv[1]["invoice_date"])
