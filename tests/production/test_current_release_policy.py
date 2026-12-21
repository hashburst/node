"""Check the versioned policy for the code actually under review."""
import json
from pathlib import Path
import subprocess
import hashburst_node

ROOT = Path(__file__).resolve().parents[2]


def test_current_release_policy():
    version = hashburst_node.__version__
    assert version in ("0.2.1", "0.2.2")
    policy = json.loads((ROOT / f"release/production-policy-v{version}.json").read_text())
    assert policy["release"] == f"v{version}"
    assert policy["release_status"] in ("candidate", "accepted")
    accepted = policy["release_status"] == "accepted"
    assert policy["capability_validated"] is accepted
    assert policy["public_distribution_authorized"] is accepted
    assert policy["production_apply_eligible"] is False
    assert policy["automatic_production_apply"] is False
    if version == "0.2.2":
        assert policy["publication_requires_verified_signature"] is True
        if accepted:
            assert policy["distribution_scope"] == "TECHNICAL_DISTRIBUTION_ONLY"
            assert policy["stakeholder_operations_required_for_distribution"] is False
            assert policy["acceptance_evidence"]["candidate_source_commit"]
            assert policy["acceptance_evidence"]["candidate_workflow_run"] > 0
    for name in ("install", "rollback"):
        subprocess.run(["sh", "-n", str(ROOT / f"packaging/{name}-v{version}.sh")], check=True)
