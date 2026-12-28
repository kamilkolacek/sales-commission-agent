"""Shared test helpers. Answer keys are read here, never in the package."""
from commission_audit.data import DATA_DIR, read_csv

SAMPLE = DATA_DIR.parent / "examples" / "sample-run"


def answer_key_calls(requests):
    """The answer key's exception calls in the shape calc.py reads ({deal_id: [call]}).
    Only for tests that need the right calls without going through the approve step."""
    kinds = {r["request_id"]: r["request_type"] for r in requests}
    out = {}
    for r in read_csv(DATA_DIR / "answer_key_exceptions.csv"):
        r = dict(r, request_type=kinds[r["request_id"]], approved_by="answer key")
        out.setdefault(r["deal_id"], []).append(r)
    return out
