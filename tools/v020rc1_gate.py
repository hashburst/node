from __future__ import annotations
import ast, hashlib, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
manifest = json.loads((ROOT / "release/manifest-v0.2.0-rc1.json").read_text())
sbom = json.loads((ROOT / "release/sbom-v0.2.0-rc1.cdx.json").read_text())
init = (ROOT / "src/hashburst_node/__init__.py").read_text()
runtime_path = ROOT / "src/hashburst_node/permanent_apply.py"
runtime = runtime_path.read_text()
exploration = (ROOT / "src/hashburst_node/exploration.py").read_text()
schema = json.loads((ROOT / "schemas/hb-mining-apply-intent-v1.schema.json").read_text())

assert manifest["release"] == "v0.2.0-rc1"
assert manifest["channel"] == "release-candidate"
assert manifest["base_commit"] == "7ad3d89c6b3d4777b52e3b43faacc002fb169876"
assert manifest["mainnet"] is False
assert manifest["production_deployment"] is False
assert manifest["real_apply_authorized"] is False
f = manifest["features"]
for k in (
    "permanent_apply",
    "permanent_apply_capability_only",
    "signed_target_bound_expiring_intent",
    "proposal_binding_required",
    "persistent_anti_replay_before_side_effect",
    "pre_state_capture_required",
    "post_apply_verification_required",
    "rollback_verification_required",
    "signed_receipt_required",
):
    assert f[k] is True, k
sec = manifest["security_invariants"]
assert sec["arbitrary_shell"] is False
assert sec["controller_supplied_executable_paths"] is False
assert sec["controller_supplied_arbitrary_urls"] is False
assert sec["explicit_production_apply_only"] is True
assert sec["one_worker_canary_required_before_production"] is True
assert "hb-mining-apply-intent-v1" in manifest["schemas"]
assert '__version__ = "0.2.0-rc1"' in init
assert runtime_path.is_file()
assert schema
ast.parse(runtime, filename=str(runtime_path))
assert "hb-mining-apply-intent-v1" not in exploration, "RC2 exploration boundary contaminated"
tree = ast.parse(runtime)
for node in ast.walk(tree):
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        names = [a.name for a in node.names]
        assert not any(n == "subprocess" or n.startswith("subprocess.") for n in names)
        assert not any(n == "urllib" or n.startswith("urllib.") for n in names)
        assert not any(n == "requests" or n.startswith("requests.") for n in names)
text = runtime.lower()
for token in ("shell=true", "http://", "https://", "controller_command", "executable_path"):
    assert token not in text, token
meta = {x["name"]: x["value"] for x in sbom["metadata"]["properties"]}
assert sbom["metadata"]["component"]["version"] == "0.2.0-rc1"
assert meta["hashburst.mainnet"] == "false"
assert meta["hashburst.production_deployment"] == "false"
assert meta["hashburst.real_apply_authorized"] == "false"
assert meta["hashburst.permanent_apply_capability"] == "true"
print("PASS: v0.2.0-rc1 static release gate")
print("R6D_RELEASE_POLICY=FAIL_CLOSED")
