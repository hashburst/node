from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from pathlib import Path

from .control.crypto import canonical, sign_envelope, verify_envelope
from .control.journal import consume, ReplayError
from .exploration import (
    BINDING_SCHEMA,
    PROPOSAL_SCHEMA,
    ExplorationError,
    RollbackError,
    digest,
    load_binding,
    sha_file,
)

APPLY_INTENT_SCHEMA = "hb-mining-apply-intent-v1"
APPLY_RECEIPT_SCHEMA = "hb-mining-apply-receipt-v1"
APPLY_SCOPE = "mining-production-apply-one-worker"
APPLY_ACTION = "permanent_apply"
PERMANENT_APPLY_ALLOWED_ADAPTERS = frozenset(("rainbowminer-json-v1", "rainbowminer-command-v1", "cpuminer-systemd-v1"))


class PermanentApplyError(RuntimeError):
    pass


def _sha_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _atomic_json(path: Path, obj: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    tmp.write_text(
        json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp, path)


def make_apply_intent(
    controller_id,
    controller_private,
    node_id,
    proposal_env,
    binding_path,
    ttl=120,
    now=None,
):
    now = int(time.time() if now is None else now)
    p = proposal_env.get("payload") or {}
    if p.get("schema") != PROPOSAL_SCHEMA:
        raise PermanentApplyError("proposal_schema_invalid")
    if p.get("node_id") != node_id:
        raise PermanentApplyError("proposal_node_binding_invalid")
    if p.get("production_apply") is not False:
        raise PermanentApplyError("proposal_must_be_shadow_origin")
    action = p.get("candidate_action") or {}
    binding = load_binding(binding_path)
    if binding.get("schema") != BINDING_SCHEMA:
        raise PermanentApplyError("binding_schema_invalid")
    if binding["node_id"] != node_id:
        raise PermanentApplyError("binding_wrong_node")
    if sha_file(binding_path) != action.get("binding_sha256"):
        raise PermanentApplyError("binding_digest_mismatch")
    if binding["binding_id"] != action.get("binding_id"):
        raise PermanentApplyError("binding_id_mismatch")
    if binding["worker_id"] != action.get("worker_id"):
        raise PermanentApplyError("worker_binding_mismatch")
    if ttl <= 0 or ttl > 300:
        raise PermanentApplyError("apply_ttl_invalid")
    expires = min(now + int(ttl), int(p.get("expires_at", 0)))
    if expires <= now:
        raise PermanentApplyError("proposal_expired")
    body = {
        "schema": APPLY_INTENT_SCHEMA,
        "intent_id": uuid.uuid4().hex,
        "controller_id": controller_id,
        "node_id": node_id,
        "worker_id": binding["worker_id"],
        "issued_at": now,
        "expires_at": expires,
        "proposal_id": p["proposal_id"],
        "proposal_sha256": digest(proposal_env),
        "candidate_action_sha256": action["action_sha256"],
        "binding_id": binding["binding_id"],
        "binding_sha256": action["binding_sha256"],
        "scope": APPLY_SCOPE,
        "action": APPLY_ACTION,
        "production_apply": True,
    }
    return sign_envelope(
        "mining-permanent-apply-intent",
        APPLY_INTENT_SCHEMA,
        controller_id,
        controller_private,
        body,
    )


def _validate(
    node_id,
    node_public,
    controller_id,
    controller_public,
    proposal_env,
    intent_env,
    binding_path,
    now,
):
    p = verify_envelope(
        proposal_env,
        "mining-exploration-proposal",
        node_public,
        node_id,
    )
    i = verify_envelope(
        intent_env,
        "mining-permanent-apply-intent",
        controller_public,
        controller_id,
    )
    if p.get("schema") != PROPOSAL_SCHEMA:
        raise PermanentApplyError("proposal_schema_invalid")
    if i.get("schema") != APPLY_INTENT_SCHEMA:
        raise PermanentApplyError("apply_intent_schema_invalid")
    if i.get("scope") != APPLY_SCOPE or i.get("action") != APPLY_ACTION:
        raise PermanentApplyError("apply_scope_denied")
    if i.get("production_apply") is not True:
        raise PermanentApplyError("explicit_production_apply_required")
    if p.get("production_apply") is not False:
        raise PermanentApplyError("proposal_origin_invalid")
    if p.get("node_id") != node_id or i.get("node_id") != node_id:
        raise PermanentApplyError("node_binding_invalid")
    if i.get("controller_id") != controller_id:
        raise PermanentApplyError("controller_binding_invalid")
    if i.get("issued_at", now + 31) > now + 30:
        raise PermanentApplyError("intent_not_yet_valid")
    if i.get("expires_at", 0) < now:
        raise PermanentApplyError("intent_expired")
    if i.get("expires_at", 0) - i.get("issued_at", 0) > 300:
        raise PermanentApplyError("intent_ttl_invalid")
    if i.get("proposal_id") != p.get("proposal_id"):
        raise PermanentApplyError("proposal_id_mismatch")
    if i.get("proposal_sha256") != digest(proposal_env):
        raise PermanentApplyError("proposal_digest_mismatch")
    action = p.get("candidate_action") or {}
    if i.get("candidate_action_sha256") != action.get("action_sha256"):
        raise PermanentApplyError("candidate_action_binding_mismatch")
    if digest({k: v for k, v in action.items() if k != "action_sha256"}) != action.get("action_sha256"):
        raise PermanentApplyError("candidate_action_digest_invalid")
    binding = load_binding(binding_path)
    if binding["node_id"] != node_id:
        raise PermanentApplyError("binding_wrong_node")
    if binding["worker_id"] != i.get("worker_id"):
        raise PermanentApplyError("worker_binding_invalid")
    if binding["binding_id"] != i.get("binding_id"):
        raise PermanentApplyError("binding_id_invalid")
    if sha_file(binding_path) != i.get("binding_sha256"):
        raise PermanentApplyError("local_binding_changed")
    if action.get("binding_sha256") != i.get("binding_sha256"):
        raise PermanentApplyError("proposal_binding_changed")
    if action.get("worker_id") != binding["worker_id"]:
        raise PermanentApplyError("proposal_worker_changed")
    # Provider selection is local-only.  No executable path, shell, script,
    # URL or controller-supplied command is accepted by this protocol.
    if binding.get("adapter") not in PERMANENT_APPLY_ALLOWED_ADAPTERS:
        raise PermanentApplyError("provider_not_allowlisted")
    return p, i, binding


def execute_permanent_apply(
    node_id,
    node_private,
    node_public,
    controller_id,
    controller_public,
    proposal_env,
    intent_env,
    binding_path,
    runtime_dir,
    replay_db,
    provider,
    clock=time.time,
):
    """Execute through a local provider object.

    R6C tests use an in-memory/fake provider only.  This function contains no
    subprocess, shell, URL fetch, executable path or network primitive.
    """
    now = int(clock())
    p, i, binding = _validate(
        node_id,
        node_public,
        controller_id,
        controller_public,
        proposal_env,
        intent_env,
        binding_path,
        now,
    )

    # Anti-replay is consumed before capture/apply or any provider side effect.
    try:
        consume(Path(replay_db), i["intent_id"], digest(intent_env))
    except ReplayError as exc:
        raise PermanentApplyError("replay_detected") from exc

    run = Path(runtime_dir) / ("apply-" + i["intent_id"])
    run.mkdir(parents=True, exist_ok=False)

    pre_state = provider.capture_state(binding)
    pre_state_sha256 = digest(pre_state)
    _atomic_json(
        run / "pre-state.json",
        {"pre_state": pre_state, "pre_state_sha256": pre_state_sha256},
    )

    target_profile = p["candidate_action"]["to_profile"]["profile"]
    outcome = "failed"
    error = None
    rollback_verified = False
    applied_verified = False

    try:
        provider.apply_transient(binding, target_profile)
        applied_verified = provider.verify_state(binding, target_profile) is True
        if not applied_verified:
            raise PermanentApplyError("apply_verification_failed")
        outcome = "committed"
    except Exception as exc:
        error = str(exc)
        try:
            provider.restore(binding, pre_state)
            rollback_verified = provider.verify_pre_state(binding, pre_state) is True
            if not rollback_verified:
                raise RollbackError("rollback_verification_failed")
            outcome = "rolled_back"
        except Exception as rollback_exc:
            outcome = "rollback_failed"
            error = error + "; rollback_error=" + str(rollback_exc)

    receipt = {
        "schema": APPLY_RECEIPT_SCHEMA,
        "apply_id": i["intent_id"],
        "intent_sha256": digest(intent_env),
        "proposal_id": p["proposal_id"],
        "proposal_sha256": digest(proposal_env),
        "candidate_action_sha256": p["candidate_action"]["action_sha256"],
        "pre_state_sha256": pre_state_sha256,
        "node_id": node_id,
        "controller_id": controller_id,
        "worker_id": binding["worker_id"],
        "scope": APPLY_SCOPE,
        "action": APPLY_ACTION,
        "production_apply": True,
        "applied_verified": applied_verified,
        "rollback_verified": rollback_verified,
        "outcome": outcome,
        "error": error,
        "finished_at": int(clock()),
    }
    env = sign_envelope(
        "mining-permanent-apply-receipt",
        APPLY_RECEIPT_SCHEMA,
        node_id,
        node_private,
        receipt,
    )
    _atomic_json(run / "receipt.signed.json", env)
    return env
