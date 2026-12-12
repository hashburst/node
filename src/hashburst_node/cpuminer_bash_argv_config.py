"""Fail-closed editor for the observed .153 multiline Bash cpuminer launcher.

This is intentionally separate from the immutable rc2 CpuminerArgvConfig.
It recognizes one narrow Bash launcher shape, exposes no pool/worker/password
values, permits only bounded tuning, performs atomic replacement, and restores
the exact protected pre-state bytes.
"""
import hashlib
import os
import re
import tempfile
from pathlib import Path


class CpuminerBashArgvConfigError(RuntimeError):
    pass


class CpuminerBashArgvConfig:
    _dir = b"/opt/cpuminer-opt-3.18.0"
    _binary = b"./cpuminer"
    _algorithm = b"yescrypt"
    _allowed = frozenset(("threads", "cpu_priority"))
    _safe_value = rb"[^ \t\r\n;&|$`<>()\\]+"
    _shape = re.compile(
        rb"\A#!/bin/bash\n"
        rb"cd /opt/cpuminer-opt-3\.18\.0\n"
        rb"\n"
        rb"\./cpuminer -a yescrypt \\\n"
        rb"  -o (" + _safe_value + rb") \\\n"
        rb"  -u (" + _safe_value + rb") \\\n"
        rb"  -p=(" + _safe_value + rb")"
        rb"(?: -t ([0-9]+))?"
        rb"(?: --cpu-priority ([0-9]+))?"
        rb"\n\Z"
    )

    def __init__(self, *, expected_launcher=None):
        self._expected = (
            str(Path(expected_launcher).resolve())
            if expected_launcher is not None else None
        )
        # Byte-exact protected pre-state stays process-local and is never
        # returned, serialized, logged or included in repr(public_state).
        self._protected = {}

    @staticmethod
    def _digest(raw):
        return hashlib.sha256(raw).hexdigest()

    def _target(self, binding):
        if not isinstance(binding, dict):
            raise CpuminerBashArgvConfigError("binding")
        if binding.get("algorithm") != "yescrypt":
            raise CpuminerBashArgvConfigError("algorithm")
        p = Path(binding.get("launcher", ""))
        if p.is_symlink() or not p.is_file():
            raise CpuminerBashArgvConfigError("launcher")
        resolved = str(p.resolve())
        if self._expected is not None and resolved != self._expected:
            raise CpuminerBashArgvConfigError("launcher_not_locally_bound")
        return p, resolved

    def _parse(self, raw):
        if b"\x00" in raw:
            raise CpuminerBashArgvConfigError("launcher_format")
        m = self._shape.fullmatch(raw)
        if not m:
            raise CpuminerBashArgvConfigError("launcher_shape")
        pool, worker, password, threads, priority = m.groups()
        t = None if threads is None else int(threads)
        pr = None if priority is None else int(priority)
        if t is not None and not 1 <= t <= 256:
            raise CpuminerBashArgvConfigError("existing_threads")
        if pr is not None and not 0 <= pr <= 5:
            raise CpuminerBashArgvConfigError("existing_cpu_priority")
        return pool, worker, password, t, pr

    def _validate_changes(self, changes):
        if not isinstance(changes, dict) or not changes:
            raise CpuminerBashArgvConfigError("changes")
        if set(changes) - self._allowed:
            raise CpuminerBashArgvConfigError("change_not_allowed")
        if "threads" in changes:
            v = changes["threads"]
            if type(v) is not int or not 1 <= v <= 256:
                raise CpuminerBashArgvConfigError("threads")
        if "cpu_priority" in changes:
            v = changes["cpu_priority"]
            if type(v) is not int or not 0 <= v <= 5:
                raise CpuminerBashArgvConfigError("cpu_priority")

    @staticmethod
    def _atomic(path, raw, mode):
        fd, tmp = tempfile.mkstemp(prefix=".hb-cpuminer-bash-", dir=str(path.parent))
        try:
            os.fchmod(fd, mode)
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
            dfd = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        finally:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass

    def capture(self, binding):
        p, resolved = self._target(binding)
        raw = p.read_bytes()
        _, _, _, threads, priority = self._parse(raw)
        # Opaque pre-state is intentionally private to the editor. Public state
        # contains no pool/worker/password and repr cannot expose those values.
        digest = self._digest(raw)
        mode = p.stat().st_mode & 0o777
        self._protected[(resolved, digest)] = (raw, mode)
        return {
            "schema": "hb-cpuminer-bash-prestate-v1",
            "target": resolved,
            "sha256": digest,
            "mode": mode,
            "algorithm": "yescrypt",
            "tuning": {"threads": threads, "cpu_priority": priority},
        }

    def apply(self, binding, changes):
        self._validate_changes(changes)
        p, _ = self._target(binding)
        raw = p.read_bytes()
        pool, worker, password, threads, priority = self._parse(raw)
        threads = changes.get("threads", threads)
        priority = changes.get("cpu_priority", priority)

        tail = b"  -p=" + password
        if threads is not None:
            tail += b" -t " + str(threads).encode("ascii")
        if priority is not None:
            tail += b" --cpu-priority " + str(priority).encode("ascii")

        rendered = (
            b"#!/bin/bash\n"
            b"cd /opt/cpuminer-opt-3.18.0\n"
            b"\n"
            b"./cpuminer -a yescrypt \\\n"
            b"  -o " + pool + b" \\\n"
            b"  -u " + worker + b" \\\n"
            + tail + b"\n"
        )
        self._atomic(p, rendered, p.stat().st_mode & 0o777)

    def restore(self, binding, pre):
        p, resolved = self._target(binding)
        if not isinstance(pre, dict) or pre.get("schema") != "hb-cpuminer-bash-prestate-v1":
            raise CpuminerBashArgvConfigError("prestate")
        if pre.get("target") != resolved:
            raise CpuminerBashArgvConfigError("prestate_target")
        digest = pre.get("sha256")
        protected = self._protected.get((resolved, digest))
        if protected is None:
            raise CpuminerBashArgvConfigError("protected_prestate_missing")
        raw, protected_mode = protected
        if self._digest(raw) != digest:
            raise CpuminerBashArgvConfigError("prestate_digest")
        mode = pre.get("mode")
        if type(mode) is not int or mode & ~0o777 or mode != protected_mode:
            raise CpuminerBashArgvConfigError("prestate_mode")
        self._parse(raw)
        self._atomic(p, raw, mode)
