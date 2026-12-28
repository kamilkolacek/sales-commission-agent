"""Stage 2: apply the plan's defaults to every deal.

For each deal this works out, in the plan's order:

    deal type     an account with a parent in the customer master is an
                  expansion, not a new logo (2.3, 2.4)
    credit        the account owner of record (4.2); a split that doesn't
                  total 100% divides equally among the AEs named (4.3)
    rate          10% / 8% / 2% by type (3.1-3.3), halved when the discount is
                  over 25% off list with no Deal Desk ticket (3.4)
    base          first-year ACV at contract price (2.1): never TCV, never list
    booking date  the countersignature date (2.5); an early renewal signed more
                  than 90 days ahead books at its start date (5.2)
    payout runs   half in the run after the booking month (8.2), half in the
                  run after the first invoice is paid in full (8.3)

A sales manager's exception request changes one of these defaults only if a
person has approved Claude Code's call to allow it (review.load_approved()).

The result is one "credit line" per deal per AE:

    {"deal_id": "D-311", "rep_id": "R-01", "deal_type": "Expansion", "share": 0.5,
     "credited_acv": 90000.0, "rate": 0.08, "commission": 7200.0,
     "booking_half": 3600.0, "collection_half": 3600.0,
     "booking_date": date(2026, 8, 27), "booking_half_run": date(2026, 9, 15),
     "collection_half_run": date(2026, 11, 15),
     "rules": [("SPLIT", "4.3", "CRM split totals 120% with no approved form; divided equally")]}
"""
import datetime as dt

from .data import money

# Which exception request type overrides which default.
REQUEST_TYPES = {"CREDIT_REASSIGN", "DEAL_TYPE", "SPLIT", "DISCOUNT_APPROVAL", "BOOKING_DATE",
                 "SPIF_CLAIM", "CLAWBACK_WAIVER", "EARLY_RENEWAL"}


def next_run(day, run_day=15):
    """Plan 8.1: runs are paid on the 15th and cover the prior month.
    An event on Aug 27 is paid in the Sep 15 run."""
    y, m = (day.year + 1, 1) if day.month == 12 else (day.year, day.month + 1)
    return dt.date(y, m, run_day)


def allowed(calls, deal_id, kind):
    """True if a person approved a call that allows this kind of exception on this deal.

    calls: {deal_id: [call, ...]} from review.load_approved(). Each call has
    request_type and call (allow or reject).
    """
    return any(c["call"] == "allow" and c["request_type"] == kind for c in calls.get(deal_id, []))


def had_paid_contract_before(customer_ids, invoices, before, months=24):
    """Plan 2.4: any paid invoice for these customers in the 24 months before a date."""
    start = before - dt.timedelta(days=round(months * 365.25 / 12))
    return any(v["customer_id"] in customer_ids and v["paid_date"] and start <= v["invoice_date"] < before
               for v in invoices.values())


def deal_type(deal, customers, invoices, calls, rules):
    """The plan's deal type (2.3, 2.4). Appends to rules when it differs from the CRM's."""
    dtype = deal["deal_type"]
    if dtype != "New logo" or allowed(calls, deal["deal_id"], "DEAL_TYPE"):
        return dtype
    cust = customers[deal["customer_id"]]
    parent = cust.get("parent_customer_id", "")
    if parent:
        rules.append(("DEAL_TYPE", "2.3", f"{cust['customer_name']} has parent {parent} "
                                          f"({customers[parent]['customer_name']}); an affiliate's deal is an expansion"))
        return "Expansion"
    if had_paid_contract_before({deal["customer_id"]}, invoices, deal["signature_date"]):
        rules.append(("DEAL_TYPE", "2.4", "paid contract in the prior 24 months, so not a new logo"))
        return "Expansion"
    return dtype


def credit_shares(deal, customers, reps, calls, rules):
    """[(rep_id, share), ...] under plan 4.2 and 4.3."""
    did = deal["deal_id"]
    if deal["split_rep_id"]:
        named = [deal["rep_id"], deal["split_rep_id"]]
        pcts = [deal["rep_split_pct"], deal["split_rep_pct"]]
        if abs(sum(pcts) - 100) > 1e-9 and not allowed(calls, did, "SPLIT"):
            rules.append(("SPLIT", "4.3", f"CRM split totals {sum(pcts):g}% with no approved form; divided equally"))
            return [(r, 1 / len(named)) for r in named]
        return [(r, p / 100) for r, p in zip(named, pcts)]
    owner_name = customers[deal["customer_id"]]["account_owner"]
    owner = next(k for k, r in reps.items() if r["rep_name"] == owner_name)
    if deal["rep_id"] != owner and not allowed(calls, did, "CREDIT_REASSIGN"):
        rules.append(("CREDIT", "4.2", f"credited to {reps[deal['rep_id']]['rep_name']} in the CRM; "
                                       f"account owner is {owner_name}, no approved reassignment"))
        return [(owner, 1.0)]
    return [(deal["rep_id"], 1.0)]


def commission_rate(deal, dtype, terms, calls, rules):
    """Plan 3.1-3.4."""
    rate = {"New logo": terms["rate_new_logo"], "Expansion": terms["rate_expansion"],
            "Renewal": terms["rate_renewal"]}[dtype]
    if (deal["discount_pct"] > terms["discount_threshold"] + 1e-9 and not deal["deal_desk_ticket"]
            and not allowed(calls, deal["deal_id"], "DISCOUNT_APPROVAL")):
        rules.append(("DISCOUNT", "3.4", f"{deal['discount_pct']:.0%} off list with no Deal Desk ticket; "
                                         f"rate halves to {rate * terms['discount_rate_factor']:.0%}"))
        rate *= terms["discount_rate_factor"]
    return rate


def booking_date(deal, dtype, terms, calls, rules):
    """Plan 2.5 and 5.2."""
    did = deal["deal_id"]
    if allowed(calls, did, "BOOKING_DATE"):
        book = deal["close_date"]
    else:
        book = deal["signature_date"]
        if deal["close_date"] != book:
            rules.append(("CUTOFF", "2.5", f"CRM close date {deal['close_date']}; countersigned {book}"))
    early = (deal["start_date"] - book).days
    if dtype == "Renewal" and early > terms["early_renewal_days"] and not allowed(calls, did, "EARLY_RENEWAL"):
        rules.append(("EARLY_RENEWAL", "5.2", f"signed {early} days before its {deal['start_date']} start; "
                                              f"books at the start date"))
        book = deal["start_date"]
    return book


def collection_run(deal, book_run, invoices, run_day):
    """Plan 8.3: the run after the first invoice is paid in full (never before the booking half).
    None if the first invoice is unpaid at the AR aging date."""
    inv = invoices.get(deal["first_invoice_id"])
    if not inv or not inv["paid_date"]:
        return None
    return max(book_run, next_run(inv["paid_date"], run_day))


def apply_defaults(data, terms, calls):
    """One credit line per deal per AE, with the plan rule behind every change from the CRM."""
    lines = []
    run_day = terms["run_day"]
    half = terms["booking_payout_share"]
    for did, deal in data["deals"].items():
        rules = []
        dtype = deal_type(deal, data["customers"], data["invoices"], calls, rules)
        shares = credit_shares(deal, data["customers"], data["reps"], calls, rules)
        rate = commission_rate(deal, dtype, terms, calls, rules)
        book = booking_date(deal, dtype, terms, calls, rules)
        book_run = next_run(book, run_day)
        coll_run = collection_run(deal, book_run, data["invoices"], run_day)
        total = deal["acv"] * rate                      # plan 2.1: first-year ACV, never TCV or list
        for rep, share in shares:
            comm = money(total * share)
            lines.append({
                "deal_id": did, "rep_id": rep, "customer_id": deal["customer_id"], "deal_type": dtype,
                "product": deal["product"], "share": share, "credited_acv": money(deal["acv"] * share),
                "rate": rate, "commission": comm,
                "booking_half": money(total * share * half),
                "collection_half": money(total * share * (1 - half)),
                "booking_date": book, "booking_half_run": book_run, "collection_half_run": coll_run,
                "rules": list(rules),
            })
    return lines
