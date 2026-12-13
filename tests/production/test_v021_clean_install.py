import json
import os
import shutil
import subprocess
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2]

@pytest.mark.skipif(os.getuid() != 0, reason="isolated root installation required")
def test_install_and_rollback(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    for name in ("hb_node.py", "src", "config", "schemas", "release", "packaging"):
        p = ROOT / name
        if p.is_dir():
            shutil.copytree(p, source / name)
        else:
            shutil.copy2(p, source / name)
    # Synthetic acceptance only in disposable test copy; never publish this policy.
    policy = source / "release/production-policy-v0.2.1.json"
    d = json.loads(policy.read_text())
    d.update(release_status="accepted", capability_validated=True,
             public_distribution_authorized=False)
    policy.write_text(json.dumps(d))
    runtime = tmp_path / "runtime"
    state = tmp_path / "state"
    state.mkdir()
    sentinel = state / "identity-sentinel"
    sentinel.write_bytes(b"synthetic identity")
    previous = runtime / "releases/v0.2.0"
    previous.mkdir(parents=True)
    (runtime / "current").symlink_to(previous)
    env = dict(os.environ, HB_NODE_STATE=str(state))
    def run(name, check=True):
        return subprocess.run(["sh", f"packaging/{name}-v0.2.1.sh", str(runtime)],
                              cwd=source, env=env, check=check, capture_output=True)
    run("install")
    assert (runtime / "current").resolve() == runtime / "releases/v0.2.1"
    assert sentinel.read_bytes() == b"synthetic identity"
    installed = runtime / "current"
    assert (installed / "src/hashburst_node/__init__.py").read_text().strip() == '__version__ = "0.2.1"'
    interrupted = state / "exploration/explore-fixture"
    interrupted.mkdir()
    (interrupted / "pre-state.json").write_text("{}")
    assert run("rollback", check=False).returncode == 5
    assert installed.resolve() == runtime / "releases/v0.2.1"
    (interrupted / "receipt.signed.json").write_text("{}")
    run("rollback")
    assert installed.resolve() == previous
    assert sentinel.read_bytes() == b"synthetic identity"
