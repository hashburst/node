import copy
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from hashburst_node.control.crypto import verify_envelope
from hashburst_node.exploration import BINDING_SCHEMA, build_proposal
from hashburst_node.permanent_apply import (
    APPLY_RECEIPT_SCHEMA,
    PermanentApplyError,
    execute_permanent_apply,
    make_apply_intent,
)
from hashburst_node.rainbowminer_provider import RainbowMinerJsonProvider


def make_case(tmp_path):
    target = tmp_path / "worker.json"
    original = b'{\n  "profile": "A",\n  "generation": 7\n}\n'
    target.write_bytes(original)

    hardware = "b" * 64
    binding = {
        "schema": BINDING_SCHEMA,
        "binding_id": "r6g-p2-binding",
        "node_id": "r6g-p2-node",
        "worker_id": "r6g-p2-worker",
        "hardware": hardware,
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
    binding_path = tmp_path / "binding.json"
    binding_path.write_text(json.dumps(binding, sort_keys=True), encoding="utf-8")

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

    node_key = Ed25519PrivateKey.generate()
    controller_key = Ed25519PrivateKey.generate()
    proposal = build_proposal(
        "r6g-p2-node", node_key, binding_path, current, candidate, ttl=120
    )
    now = proposal["payload"]["created_at"]
    intent = make_apply_intent(
        "r6g-p2-controller",
        controller_key,
        "r6g-p2-node",
        proposal,
        binding_path,
        ttl=60,
        now=now,
    )
    return {
        "target": target,
        "original": original,
        "binding": binding,
        "binding_path": binding_path,
        "node_key": node_key,
        "controller_key": controller_key,
        "proposal": proposal,
        "intent": intent,
        "now": now,
        "runtime": tmp_path / "runtime",
        "replay": tmp_path / "anti-replay.sqlite",
    }


def execute(c, provider=None, intent=None, runtime=None):
    return execute_permanent_apply(
        "r6g-p2-node",
        c["node_key"],
        c["node_key"].public_key(),
        "r6g-p2-controller",
        c["controller_key"].public_key(),
        c["proposal"],
        intent or c["intent"],
        c["binding_path"],
        runtime or c["runtime"],
        c["replay"],
        provider or RainbowMinerJsonProvider(),
        clock=lambda: c["now"],
    )


def test_full_signed_e2e_commits_only_temp_target(tmp_path):
    c = make_case(tmp_path)
    env = execute(c)
    receipt = verify_envelope(
        env,
        "mining-permanent-apply-receipt",
        c["node_key"].public_key(),
        "r6g-p2-node",
    )
    assert receipt["schema"] == APPLY_RECEIPT_SCHEMA
    assert receipt["worker_id"] == "r6g-p2-worker"
    assert receipt["production_apply"] is True
    assert receipt["outcome"] == "committed"
    assert receipt["applied_verified"] is True
    assert json.loads(c["target"].read_text())["profile"] == "B"
    assert (c["runtime"] / ("apply-" + c["intent"]["payload"]["intent_id"]) /
            "pre-state.json").is_file()
    assert (c["runtime"] / ("apply-" + c["intent"]["payload"]["intent_id"]) /
            "receipt.signed.json").is_file()


def test_replay_rejected_before_provider_side_effect(tmp_path):
    c = make_case(tmp_path)
    execute(c)
    class BombProvider:
        def __getattribute__(self, name):
            if name.startswith("_"):
                return object.__getattribute__(self, name)
            raise AssertionError("provider_side_effect_on_replay")
    with pytest.raises(PermanentApplyError, match="replay_detected"):
        execute(c, provider=BombProvider(), runtime=tmp_path / "runtime2")


def test_binding_mutation_rejected_before_provider_side_effect(tmp_path):
    c = make_case(tmp_path)
    b = json.loads(c["binding_path"].read_text())
    b["worker_id"] = "other-worker"
    c["binding_path"].write_text(json.dumps(b), encoding="utf-8")
    before = c["target"].read_bytes()
    with pytest.raises(Exception):
        execute(c)
    assert c["target"].read_bytes() == before


def test_failed_apply_verification_restores_byte_exact_prestate(tmp_path):
    c = make_case(tmp_path)
    class FailVerifyOnce(RainbowMinerJsonProvider):
        def __init__(self):
            self.n = 0
        def verify_state(self, binding, profile):
            self.n += 1
            return False
    env = execute(c, provider=FailVerifyOnce())
    receipt = env["payload"]
    assert receipt["outcome"] == "rolled_back"
    assert receipt["rollback_verified"] is True
    assert c["target"].read_bytes() == c["original"]


def test_wrong_controller_signature_rejected_before_write(tmp_path):
    c = make_case(tmp_path)
    other = Ed25519PrivateKey.generate()
    bad = make_apply_intent(
        "r6g-p2-controller",
        other,
        "r6g-p2-node",
        c["proposal"],
        c["binding_path"],
        ttl=60,
        now=c["now"],
    )
    before = c["target"].read_bytes()
    with pytest.raises(Exception):
        execute(c, intent=bad)
    assert c["target"].read_bytes() == before
