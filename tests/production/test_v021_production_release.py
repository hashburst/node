import json
import os
import subprocess
from pathlib import Path
import hashburst_node

ROOT = Path(__file__).resolve().parents[2]

def test_version_and_candidate_policy():
    assert hashburst_node.__version__ == "0.2.1"
    p = json.loads((ROOT / "release/production-policy-v0.2.1.json").read_text())
    assert p["release"] == "v0.2.1"
    assert p["automatic_production_apply"] is False
    assert p["production_apply_eligible"] is False
    assert p["release_status"] == "candidate"
    assert p["public_distribution_authorized"] is False

def test_packaging_syntax():
    for name in ("install", "rollback"):
        subprocess.run(["sh", "-n", str(ROOT / f"packaging/{name}-v0.2.1.sh")], check=True)

def test_candidate_rejected_without_state_creation(tmp_path):
    target = tmp_path / "runtime"
    state = tmp_path / "state"
    env = dict(os.environ, HB_NODE_STATE=str(state), PYTHONOPTIMIZE="2")
    result = subprocess.run(["sh", "packaging/install-v0.2.1.sh", str(target)], cwd=ROOT, env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert not target.exists()
    assert not state.exists()
    if os.getuid() == 0:
        assert "policy rejected" in result.stderr
