"""Stage 2: the plan terms, and a check that they match the plan's own words.

plan_terms.csv is the structured copy of comp_plan_fy2026.md that the math
runs on. If someone types a rate wrong in one of the two, commission is wrong
on every deal. So before anything else, each term is looked up in the plan
section it names, and the run stops (TERMS_MISMATCH) if the plan doesn't say it.

    terms = load_terms()
    terms["rate_expansion"]      -> 0.08
    terms.section("rate_expansion") -> "3.2"
"""
import datetime as dt
import re
from pathlib import Path

from .data import DATA_DIR, read_csv

# How each kind of term is written in the plan text.
PERCENT_TERMS = {"rate_new_logo", "rate_expansion", "rate_renewal", "discount_threshold",
                 "discount_rate_factor", "ramp_quota_factor", "accel_band1_floor", "accel_band1_extra",
                 "accel_band2_floor", "accel_band2_extra", "booking_payout_share"}
DAY_TERMS = {"early_renewal_days", "clawback_days_past_due", "cancel_clawback_days"}
DOLLAR_TERMS = {"spif_amount", "spif_min_acv"}
DATE_TERMS = {"spif_start", "spif_end"}
TEXT_TERMS = {"spif_product"}
ORDINAL_TERMS = {"run_day"}
ALL_TERMS = PERCENT_TERMS | DAY_TERMS | DOLLAR_TERMS | DATE_TERMS | TEXT_TERMS | ORDINAL_TERMS


class TermsMismatch(Exception):
    """plan_terms.csv and comp_plan_fy2026.md disagree. The run must stop."""


class Terms(dict):
    """term -> typed value, plus the plan section each one comes from."""

    def __init__(self, values, sections):
        super().__init__(values)
        self._sections = sections

    def section(self, term):
        return self._sections[term]


def _typed(term, text):
    if term in DATE_TERMS:
        return dt.date.fromisoformat(text)
    if term in TEXT_TERMS:
        return text
    if term in DAY_TERMS or term in ORDINAL_TERMS:
        return int(text)
    return float(text)


def load_terms(path=DATA_DIR / "plan_terms.csv"):
    values, sections = {}, {}
    for r in read_csv(path):
        values[r["term"]] = _typed(r["term"], r["value"])
        sections[r["term"]] = r["plan_section"]
    return Terms(values, sections)


def plan_sections(path=DATA_DIR / "comp_plan_fy2026.md"):
    """{"3.2": "Expansion: 8% of ACV.", ...} from the numbered paragraphs of the plan."""
    text = Path(path).read_text(encoding="utf-8")
    out = {}
    for block in re.split(r"\n\s*\n", text):
        m = re.match(r"\s*(\d+\.\d+)\s+(.*)", block, re.S)
        if m:
            out[m.group(1)] = " ".join(m.group(2).split())
    return out


def how_the_plan_says_it(term, value):
    """A regular expression for the way the plan's text writes this term's value."""
    if term in PERCENT_TERMS:
        # (?<![\d.]) stops "25%" matching inside "125%"
        return r"(?<![\d.])" + re.escape(f"{value * 100:g}%")
    if term in DAY_TERMS:
        return rf"\b{value}\b(\s+or more)?\s+days"
    if term in DOLLAR_TERMS:
        return re.escape(f"${value:,.0f}") + r"(?![\d,])"
    if term in DATE_TERMS:
        return re.escape(f"{value:%B} {value.day}, {value.year}")
    if term in ORDINAL_TERMS:
        return rf"\b{value}th\b"
    return re.escape(str(value))


def check_terms(terms, plan_path=DATA_DIR / "comp_plan_fy2026.md"):
    """Raise TermsMismatch listing every term the plan text doesn't support.

    Also fails if a term the math needs is missing from plan_terms.csv.
    Returns the list of (term, value, section) checked, for tieout.md.
    """
    sections = plan_sections(plan_path)
    problems, checked = [], []
    for term in sorted(ALL_TERMS - set(terms)):
        problems.append(f"{term} is missing from plan_terms.csv")
    for term, value in terms.items():
        sec = terms.section(term)
        if term not in ALL_TERMS:
            problems.append(f"{term} is not a term this agent knows")
        elif sec not in sections:
            problems.append(f"{term}: plan section {sec} does not exist")
        elif not re.search(how_the_plan_says_it(term, value), sections[sec]):
            problems.append(f"{term} = {value}: plan section {sec} does not say this "
                            f"(\"{sections[sec][:90]}...\")")
        else:
            checked.append((term, value, sec))
    if problems:
        raise TermsMismatch("TERMS_MISMATCH: " + "; ".join(problems))
    return checked
