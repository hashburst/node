from __future__ import annotations

import hashlib
import json
import os
import uuid
from copy import deepcopy
from pathlib import Path

from .exploration import BINDING_SCHEMA


class RainbowMinerProviderError(RuntimeError):
    pass


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _binding(binding: dict) -> dict:
    if not isinstance(binding, dict) or binding.get("schema") != BINDING_SCHEMA:
        raise RainbowMinerProviderError("binding_schema_invalid")
    if binding.get("adapter") != "rainbowminer-json-v1":
        raise RainbowMinerProviderError("provider_adapter_denied")
    target = binding.get("target")
    if not isinstance(target, str) or not target:
        raise RainbowMinerProviderError("binding_target_invalid")
    profiles = binding.get("allowed_profiles")
    if not isinstance(profiles, dict) or not profiles:
        raise RainbowMinerProviderError("allowed_profiles_invalid")
    return binding


def _target(binding: dict) -> Path:
    b = _binding(binding)
    p = Path(b["target"])
    # Target identity is local-binding-owned. Symlink targets are denied so
    # their destination cannot be swapped between authorization and apply.
    if p.is_symlink():
        raise RainbowMinerProviderError("symlink_target_denied")
    try:
        p = p.resolve(strict=True)
    except FileNotFoundError as exc:
        raise RainbowMinerProviderError("target_missing") from exc
    if not p.is_file():
        raise RainbowMinerProviderError("target_not_regular_file")
    return p


def _profile_document(binding: dict, profile: str) -> dict:
    b = _binding(binding)
    if not isinstance(profile, str) or profile not in b["allowed_profiles"]:
        raise RainbowMinerProviderError("profile_not_locally_allowlisted")
    spec = b["allowed_profiles"][profile]
    if not isinstance(spec, dict):
        raise RainbowMinerProviderError("profile_spec_invalid")
    doc = spec.get("document")
    if not isinstance(doc, dict):
        raise RainbowMinerProviderError("profile_document_invalid")
    if doc.get("profile") != profile:
        raise RainbowMinerProviderError("profile_document_identity_mismatch")
    return deepcopy(doc)


def _canonical_document(doc: dict) -> bytes:
    return (json.dumps(doc, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _atomic_write(path: Path, raw: bytes) -> None:
    tmp = path.with_name(path.name + ".r6g-" + uuid.uuid4().hex)
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        dfd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass


class RainbowMinerJsonProvider:
    """Local-only provider for a SHA-bound rainbowminer-json-v1 binding.

    It accepts no executable path, shell fragment, URL or controller-supplied
    target. The target and profile documents come only from the local binding.
    """

    def capture_state(self, binding: dict) -> dict:
        p = _target(binding)
        raw = p.read_bytes()
        try:
            parsed = json.loads(raw)
        except Exception as exc:
            raise RainbowMinerProviderError("target_json_invalid") from exc
        if not isinstance(parsed, dict):
            raise RainbowMinerProviderError("target_json_not_object")
        return {
            "adapter": "rainbowminer-json-v1",
            "target": str(p),
            "sha256": _sha(raw),
            "bytes_hex": raw.hex(),
        }

    def apply_transient(self, binding: dict, profile: str) -> None:
        p = _target(binding)
        doc = _profile_document(binding, profile)
        _atomic_write(p, _canonical_document(doc))

    def verify_state(self, binding: dict, profile: str) -> bool:
        p = _target(binding)
        expected = _canonical_document(_profile_document(binding, profile))
        return p.read_bytes() == expected

    def restore(self, binding: dict, pre_state: dict) -> None:
        p = _target(binding)
        if not isinstance(pre_state, dict):
            raise RainbowMinerProviderError("pre_state_invalid")
        if pre_state.get("adapter") != "rainbowminer-json-v1":
            raise RainbowMinerProviderError("pre_state_adapter_invalid")
        if pre_state.get("target") != str(p):
            raise RainbowMinerProviderError("pre_state_target_mismatch")
        raw_hex = pre_state.get("bytes_hex")
        expected_sha = pre_state.get("sha256")
        if not isinstance(raw_hex, str) or not isinstance(expected_sha, str):
            raise RainbowMinerProviderError("pre_state_material_invalid")
        try:
            raw = bytes.fromhex(raw_hex)
        except ValueError as exc:
            raise RainbowMinerProviderError("pre_state_bytes_invalid") from exc
        if _sha(raw) != expected_sha:
            raise RainbowMinerProviderError("pre_state_digest_invalid")
        _atomic_write(p, raw)

    def verify_pre_state(self, binding: dict, pre_state: dict) -> bool:
        p = _target(binding)
        if not isinstance(pre_state, dict) or pre_state.get("target") != str(p):
            return False
        expected = pre_state.get("sha256")
        if not isinstance(expected, str):
            return False
        return _sha(p.read_bytes()) == expected
