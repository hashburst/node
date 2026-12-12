"""R6B RED: permanent production APPLY authorization contract.

Test-first only.  These tests define the minimum fail-closed protocol surface
that must exist before any real APPLY implementation, canary, or promotion.
"""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "hashburst_node"
SCHEMAS = ROOT / "schemas"

APPLY_SCHEMA = "hb-mining-apply-intent-v1"
APPLY_SCOPE = "mining-production-apply-one-worker"


def _runtime_text():
    return "\n".join(
        p.read_text(encoding="utf-8")
        for p in sorted(SRC.glob("*.py"))
    )


def test_permanent_apply_intent_schema_is_materialized():
    candidates = list(SCHEMAS.glob("*apply*intent*.json"))
    assert candidates, (
        "R6B_EXPECTED_RED: permanent APPLY intent schema is absent"
    )
    docs = [json.loads(p.read_text(encoding="utf-8")) for p in candidates]
    assert any(APPLY_SCHEMA in json.dumps(d, sort_keys=True) for d in docs), (
        "R6B_EXPECTED_RED: hb-mining-apply-intent-v1 schema is absent"
    )


def test_runtime_declares_distinct_privileged_apply_scope():
    text = _runtime_text()
    assert APPLY_SCHEMA in text, (
        "R6B_EXPECTED_RED: runtime permanent APPLY protocol is absent"
    )
    assert APPLY_SCOPE in text, (
        "R6B_EXPECTED_RED: distinct one-worker production APPLY scope is absent"
    )


def test_runtime_contract_requires_fail_closed_authorization_primitives():
    text = _runtime_text().lower()
    required = (
        "proposal",
        "intent",
        "expires",
        "replay",
        "pre_state",
        "rollback",
        "receipt",
    )
    missing = [term for term in required if term not in text]
    assert not missing and APPLY_SCHEMA.lower() in text, (
        "R6B_EXPECTED_RED: authorized permanent APPLY contract absent; "
        f"missing={missing}"
    )
