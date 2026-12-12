import json
from pathlib import Path

import hashburst_node

ROOT = Path(__file__).resolve().parents[2]


def test_final_package_version():
    assert hashburst_node.__version__ == "0.2.0"


def test_production_policy_exists_and_is_bounded():
    path = ROOT / "release" / "production-policy-v0.2.0.json"
    assert path.is_file()

    d = json.loads(path.read_text())

    assert d["schema"] == "hashburst-node-production-policy-v1"
    assert d["release"] == "v0.2.0"
    assert d["capability_validated"] is True
    assert d["production_apply_eligible"] is True
    assert d["automatic_production_apply"] is False
    assert d["public_distribution_authorized"] is False
    assert d["r6h_decision"] == "PROMOTE"


def test_production_installer_and_rollback_exist():
    install = ROOT / "packaging/install-v0.2.0.sh"
    rollback = ROOT / "packaging/rollback-v0.2.0.sh"

    assert install.is_file()
    assert rollback.is_file()
    assert install.stat().st_size > 0
    assert rollback.stat().st_size > 0
