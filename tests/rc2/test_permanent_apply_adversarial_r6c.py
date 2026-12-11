import copy
import json
import tempfile
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from hashburst_node.control.crypto import verify_envelope
from hashburst_node.exploration import (
    BINDING_SCHEMA,
    build_proposal,
    digest,
    sign_envelope,
)
from hashburst_node.permanent_apply import (
    APPLY_ACTION,
    APPLY_INTENT_SCHEMA,
    APPLY_RECEIPT_SCHEMA,
    APPLY_SCOPE,
    PermanentApplyError,
    execute_permanent_apply,
    make_apply_intent,
)


class FakeProvider:
    def __init__(self):
        self.state = {"profile": "A", "generation": 1}
        self.calls = []
        self.fail_verify = False
        self.fail_rollback_verify = False

    def capture_state(self, binding):
        self.calls.append("capture")
        return copy.deepcopy(self.state)

    def apply_transient(self, binding, profile):
        self.calls.append("apply")
        self.state = {"profile": profile, "generation": 2}

    def verify_state(self, binding, profile):
        self.calls.append("verify")
        return (not self.fail_verify) and self.state["profile"] == profile

    def restore(self, binding, pre_state):
        self.calls.append("restore")
        self.state = copy.deepcopy(pre_state)

    def verify_pre_state(self, binding, pre_state):
        self.calls.append("verify_pre")
        return (not self.fail_rollback_verify) and self.state == pre_state


@pytest.fixture
def case():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        node_key = Ed25519PrivateKey.generate()
        controller_key = Ed25519PrivateKey.generate()
        binding_path = root / "binding.json"
        target = root / "worker.json"
        target.write_text('{"profile":"A"}\n', encoding="utf-8")
        hardware = "h" * 64
        binding = {
            "schema": BINDING_SCHEMA,
            "binding_id": "bind-1",
            "node_id": "node-1",
            "worker_id": "worker-1",
            "hardware": hardware,
            "adapter": "rainbowminer-json-v1",
            "target": str(target),
            "watchdog_policy": {
                "max_temperature_c": 75,
                "max_duration_seconds": 2,
                "max_telemetry_age_seconds": 5,
            },
            "allowed_profiles": {
                "A": {"document": {"profile": "A"}},
                "B": {"document": {"profile": "B"}},
            },
        }
        binding_path.write_text(json.dumps(binding), encoding="utf-8")
        current = {
            "hardware": hardware,
            "profile": "A",
            "workload": [{
                "algorithms": ["RandomX"],
                "devices": [{"name": "CPU"}],
                "miner": "Xmrig",
                "pools": ["Nanopool"],
                "version": "1",
            }],
        }
        candidate = copy.deepcopy(current)
        candidate["profile"] = "B"
        candidate["workload"][0]["version"] = "2"
        proposal = build_proposal(
            "node-1", node_key, binding_path, current, candidate, ttl=120
        )
        now = proposal["payload"]["created_at"]
        intent = make_apply_intent(
            "controller-1",
            controller_key,
            "node-1",
            proposal,
            binding_path,
            ttl=60,
            now=now,
        )
        yield {
            "root": root,
            "node_key": node_key,
            "controller_key": controller_key,
            "binding_path": binding_path,
            "proposal": proposal,
            "intent": intent,
            "now": now,
        }


def execute(case, provider, intent=None, suffix="run"):
    return execute_permanent_apply(
        "node-1",
        case["node_key"],
        case["node_key"].public_key(),
        "controller-1",
        case["controller_key"].public_key(),
        case["proposal"],
        intent or case["intent"],
        case["binding_path"],
        case["root"] / suffix,
        case["root"] / "anti-replay.sqlite",
        provider,
        clock=lambda: case["now"],
    )


def test_success_is_explicit_one_worker_signed_receipt(case):
    provider = FakeProvider()
    env = execute(case, provider)
    payload = verify_envelope(
        env,
        "mining-permanent-apply-receipt",
        case["node_key"].public_key(),
        "node-1",
    )
    assert payload["schema"] == APPLY_RECEIPT_SCHEMA
    assert payload["scope"] == APPLY_SCOPE
    assert payload["action"] == APPLY_ACTION
    assert payload["production_apply"] is True
    assert payload["worker_id"] == "worker-1"
    assert payload["outcome"] == "committed"
    assert payload["applied_verified"] is True
    assert provider.calls == ["capture", "apply", "verify"]


def test_replay_is_rejected_before_provider_side_effect(case):
    first = FakeProvider()
    execute(case, first, suffix="first")
    replay = FakeProvider()
    with pytest.raises(PermanentApplyError, match="replay_detected"):
        execute(case, replay, suffix="second")
    assert replay.calls == []


def test_tampered_signed_intent_is_rejected_before_provider(case):
    intent = copy.deepcopy(case["intent"])
    intent["payload"]["worker_id"] = "evil"
    provider = FakeProvider()
    with pytest.raises(Exception):
        execute(case, provider, intent=intent)
    assert provider.calls == []


def test_resigned_wrong_scope_is_rejected_before_provider(case):
    body = copy.deepcopy(case["intent"]["payload"])
    body["scope"] = "mining-controlled-exploration"
    intent = sign_envelope(
        "mining-permanent-apply-intent",
        APPLY_INTENT_SCHEMA,
        "controller-1",
        case["controller_key"],
        body,
    )
    provider = FakeProvider()
    with pytest.raises(PermanentApplyError, match="apply_scope_denied"):
        execute(case, provider, intent=intent)
    assert provider.calls == []


def test_expired_intent_is_rejected_before_provider(case):
    body = copy.deepcopy(case["intent"]["payload"])
    body["expires_at"] = case["now"] - 1
    intent = sign_envelope(
        "mining-permanent-apply-intent",
        APPLY_INTENT_SCHEMA,
        "controller-1",
        case["controller_key"],
        body,
    )
    provider = FakeProvider()
    with pytest.raises(PermanentApplyError, match="intent_expired"):
        execute(case, provider, intent=intent)
    assert provider.calls == []


def test_binding_change_is_rejected_before_provider(case):
    binding = json.loads(case["binding_path"].read_text(encoding="utf-8"))
    binding["worker_id"] = "evil"
    case["binding_path"].write_text(json.dumps(binding), encoding="utf-8")
    provider = FakeProvider()
    with pytest.raises(PermanentApplyError):
        execute(case, provider)
    assert provider.calls == []


def test_failed_verification_rolls_back_and_verifies(case):
    provider = FakeProvider()
    provider.fail_verify = True
    env = execute(case, provider)
    payload = env["payload"]
    assert payload["outcome"] == "rolled_back"
    assert payload["applied_verified"] is False
    assert payload["rollback_verified"] is True
    assert provider.state == {"profile": "A", "generation": 1}
    assert provider.calls == ["capture", "apply", "verify", "restore", "verify_pre"]


def test_rollback_failure_is_explicit(case):
    provider = FakeProvider()
    provider.fail_verify = True
    provider.fail_rollback_verify = True
    env = execute(case, provider)
    payload = env["payload"]
    assert payload["outcome"] == "rollback_failed"
    assert payload["rollback_verified"] is False
    assert "rollback_verification_failed" in payload["error"]


def test_pre_state_is_captured_before_apply(case):
    provider = FakeProvider()
    execute(case, provider)
    assert provider.calls.index("capture") < provider.calls.index("apply")


def test_runtime_has_no_shell_subprocess_url_or_controller_executable_surface():
    import ast
    import hashburst_node.permanent_apply as module

    text = Path(module.__file__).read_text(encoding="utf-8")
    tree = ast.parse(text)
    forbidden_import_roots = {"subprocess", "requests", "urllib", "http", "socket"}
    imported_roots = set()
    executable_calls = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name):
                executable_calls.add(fn.id.lower())
            elif isinstance(fn, ast.Attribute):
                executable_calls.add(fn.attr.lower())

    assert imported_roots.isdisjoint(forbidden_import_roots)
    assert executable_calls.isdisjoint(
        {"system", "popen", "run", "call", "check_call", "check_output"}
    )
