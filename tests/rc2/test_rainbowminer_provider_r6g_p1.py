import ast
import copy
import json
from pathlib import Path

import pytest

from hashburst_node.exploration import BINDING_SCHEMA
from hashburst_node.rainbowminer_provider import (
    RainbowMinerJsonProvider,
    RainbowMinerProviderError,
)


@pytest.fixture
def case(tmp_path):
    target = tmp_path / "worker.json"
    original = b'{\n  "profile": "A",\n  "generation": 7\n}\n'
    target.write_bytes(original)
    binding = {
        "schema": BINDING_SCHEMA,
        "binding_id": "r6g-p1-bind",
        "node_id": "r6g-p1-node",
        "worker_id": "r6g-p1-worker",
        "hardware": "a" * 64,
        "adapter": "rainbowminer-json-v1",
        "target": str(target),
        "watchdog_policy": {
            "max_temperature_c": 75,
            "max_duration_seconds": 2,
            "max_telemetry_age_seconds": 5,
        },
        "allowed_profiles": {
            "A": {"document": {"profile": "A", "generation": 7}},
            "B": {"document": {"profile": "B", "generation": 8}},
        },
    }
    return target, binding, original


def test_capture_apply_verify_restore_is_byte_exact(case):
    target, binding, original = case
    p = RainbowMinerJsonProvider()
    pre = p.capture_state(binding)
    assert bytes.fromhex(pre["bytes_hex"]) == original
    p.apply_transient(binding, "B")
    assert p.verify_state(binding, "B") is True
    assert target.read_bytes() != original
    p.restore(binding, pre)
    assert p.verify_pre_state(binding, pre) is True
    assert target.read_bytes() == original


def test_unknown_profile_rejected_before_write(case):
    target, binding, original = case
    with pytest.raises(RainbowMinerProviderError, match="profile_not_locally_allowlisted"):
        RainbowMinerJsonProvider().apply_transient(binding, "EVIL")
    assert target.read_bytes() == original


def test_wrong_adapter_rejected_before_write(case):
    target, binding, original = case
    binding["adapter"] = "rainbowminer-command-v1"
    with pytest.raises(RainbowMinerProviderError, match="provider_adapter_denied"):
        RainbowMinerJsonProvider().apply_transient(binding, "B")
    assert target.read_bytes() == original


def test_profile_document_identity_must_match_local_key(case):
    target, binding, original = case
    binding["allowed_profiles"]["B"]["document"]["profile"] = "C"
    with pytest.raises(RainbowMinerProviderError, match="profile_document_identity_mismatch"):
        RainbowMinerJsonProvider().apply_transient(binding, "B")
    assert target.read_bytes() == original


def test_symlink_target_denied(case, tmp_path):
    target, binding, original = case
    link = tmp_path / "link.json"
    link.symlink_to(target)
    binding["target"] = str(link)
    with pytest.raises(RainbowMinerProviderError, match="symlink_target_denied"):
        RainbowMinerJsonProvider().capture_state(binding)
    assert target.read_bytes() == original


def test_tampered_prestate_denied_without_restore(case):
    target, binding, original = case
    p = RainbowMinerJsonProvider()
    pre = p.capture_state(binding)
    p.apply_transient(binding, "B")
    after = target.read_bytes()
    bad = copy.deepcopy(pre)
    bad["bytes_hex"] = b'{"profile":"EVIL"}\n'.hex()
    with pytest.raises(RainbowMinerProviderError, match="pre_state_digest_invalid"):
        p.restore(binding, bad)
    assert target.read_bytes() == after


def test_prestate_target_binding_cannot_change(case, tmp_path):
    target, binding, original = case
    p = RainbowMinerJsonProvider()
    pre = p.capture_state(binding)
    other = tmp_path / "other.json"
    other.write_bytes(original)
    binding["target"] = str(other)
    with pytest.raises(RainbowMinerProviderError, match="pre_state_target_mismatch"):
        p.restore(binding, pre)
    assert target.read_bytes() == original


def test_runtime_has_no_shell_subprocess_network_or_dynamic_execution():
    import hashburst_node.rainbowminer_provider as module

    text = Path(module.__file__).read_text(encoding="utf-8")
    tree = ast.parse(text)
    forbidden_imports = {"subprocess", "requests", "urllib", "http", "socket"}
    imported = set()
    calls = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name):
                calls.add(fn.id.lower())
            elif isinstance(fn, ast.Attribute):
                calls.add(fn.attr.lower())
    assert imported.isdisjoint(forbidden_imports)
    assert calls.isdisjoint(
        {"system", "popen", "run", "call", "check_call", "check_output", "eval", "exec"}
    )


def test_provider_exposes_exact_required_interface():
    p = RainbowMinerJsonProvider()
    required = {
        "capture_state", "apply_transient", "verify_state", "restore", "verify_pre_state"
    }
    assert required <= {name for name in dir(p) if callable(getattr(p, name, None))}
