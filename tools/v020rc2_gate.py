import json
from pathlib import Path
m=json.loads(Path("release/manifest-v0.2.0-rc2.json").read_text())
assert m["release"]=="v0.2.0-rc2"
assert m["channel"]=="release-candidate"
assert m["base_tag"]=="v0.2.0-rc1"
assert m["mainnet"] is False
assert m["production_apply"] is False
assert m["real_apply_authorized"] is False
assert m["canary_executed"] is False
c=m["capabilities"]
assert c["permanent_apply_contract"] is True
assert c["cpuminer_systemd_adapter"] is True
assert c["typed_cpuminer_service_orchestration"] is True
assert c["fixed_cpuminer_systemd_controller"] is True
s=m["security"]
assert s["arbitrary_shell"] is False
assert s["controller_supplied_executable_paths"] is False
assert s["controller_supplied_service_names"] is False
assert s["controller_supplied_urls"] is False
assert s["historical_rc2_boundary_preserved"] is True
print("PASS: v0.2.0-rc2 static release gate")
print("R6G_RELEASE_POLICY=FAIL_CLOSED")
