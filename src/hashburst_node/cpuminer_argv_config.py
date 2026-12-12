"""Bounded local editor for the pinned cpuminer launcher.

This module does not execute shell, subprocesses, URLs, network requests or
caller-selected commands. It parses one narrowly defined launcher line,
permits only threads/cpu-priority tuning, atomically replaces the locally
bound launcher, and can restore its exact bytes.
"""
import hashlib
import os
import re
import tempfile
from pathlib import Path


class CpuminerArgvConfigError(RuntimeError):
    pass


class CpuminerArgvConfig:
    _binary="/opt/cpuminer-opt-3.18.0/cpuminer"
    _algorithm="yescrypt"
    _allowed=frozenset(("threads","cpu_priority"))
    _sha=re.compile(r"^[0-9a-f]{64}$")
    _line=re.compile(
        rb"^exec /opt/cpuminer-opt-3\.18\.0/cpuminer "
        rb"-a yescrypt -o ([^ \t\r\n;&|$`]+) "
        rb"-u ([^ \t\r\n;&|$`]+) -p ([^ \t\r\n;&|$`]+) "
        rb"-t ([0-9]+) --cpu-priority ([0-9]+)$"
    )

    def __init__(self, *, expected_launcher=None):
        self._expected = (
            str(Path(expected_launcher).resolve())
            if expected_launcher is not None else None
        )

    @staticmethod
    def _digest(raw):
        return hashlib.sha256(raw).hexdigest()

    def _target(self,b):
        if not isinstance(b,dict):
            raise CpuminerArgvConfigError("binding")
        if b.get("adapter")!="cpuminer-systemd-v1":
            raise CpuminerArgvConfigError("adapter")
        if b.get("unit")!="cpuminer.service":
            raise CpuminerArgvConfigError("unit")
        if b.get("binary")!=self._binary or b.get("algorithm")!=self._algorithm:
            raise CpuminerArgvConfigError("runtime_identity")
        p=Path(b.get("launcher",""))
        if p.is_symlink() or not p.is_file():
            raise CpuminerArgvConfigError("launcher")
        resolved=str(p.resolve())
        if self._expected is not None and resolved!=self._expected:
            raise CpuminerArgvConfigError("launcher_not_locally_bound")
        return p,resolved

    def _parse(self,raw):
        if b"\x00" in raw or not raw.startswith(b"#!/bin/sh\n"):
            raise CpuminerArgvConfigError("launcher_format")
        lines=raw.splitlines()
        if len(lines)!=2:
            raise CpuminerArgvConfigError("launcher_command_count")
        m=self._line.fullmatch(lines[1])
        if not m:
            raise CpuminerArgvConfigError("launcher_argv")
        pool,worker,password,threads,priority=m.groups()
        t=int(threads); pr=int(priority)
        if not 1<=t<=256 or not 0<=pr<=5:
            raise CpuminerArgvConfigError("existing_tuning_bounds")
        return pool,worker,password,t,pr

    def capture(self,b):
        p,resolved=self._target(b)
        raw=p.read_bytes()
        if self._digest(raw)!=b.get("launcher_sha256"):
            raise CpuminerArgvConfigError("launcher_identity_drift")
        pool,worker,password,t,pr=self._parse(raw)
        # No raw pool/worker/password is returned or persisted in state.
        return {
            "schema":"hb-cpuminer-argv-prestate-v1",
            "target":resolved,
            "sha256":self._digest(raw),
            "bytes_hex":raw.hex(),
            "mode":p.stat().st_mode & 0o777,
            "algorithm":self._algorithm,
            "tuning":{"threads":t,"cpu_priority":pr},
        }

    def _validate_changes(self,changes):
        if not isinstance(changes,dict) or not changes:
            raise CpuminerArgvConfigError("changes")
        if set(changes)-self._allowed:
            raise CpuminerArgvConfigError("change_not_allowed")
        if "threads" in changes:
            v=changes["threads"]
            if type(v) is not int or not 1<=v<=256:
                raise CpuminerArgvConfigError("threads")
        if "cpu_priority" in changes:
            v=changes["cpu_priority"]
            if type(v) is not int or not 0<=v<=5:
                raise CpuminerArgvConfigError("cpu_priority")

    def _atomic(self,p,raw,mode):
        parent=p.parent
        fd,tmp=tempfile.mkstemp(prefix=".hb-cpuminer-launcher-",dir=str(parent))
        try:
            os.fchmod(fd,mode)
            with os.fdopen(fd,"wb") as f:
                f.write(raw); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,p)
            dfd=os.open(str(parent),os.O_RDONLY)
            try: os.fsync(dfd)
            finally: os.close(dfd)
        finally:
            try: os.unlink(tmp)
            except FileNotFoundError: pass

    def apply(self,b,changes):
        self._validate_changes(changes)
        p,_=self._target(b)
        raw=p.read_bytes()
        if self._digest(raw)!=b.get("launcher_sha256"):
            raise CpuminerArgvConfigError("launcher_identity_drift")
        pool,worker,password,t,pr=self._parse(raw)
        t=changes.get("threads",t); pr=changes.get("cpu_priority",pr)
        line=(
            b"exec "+self._binary.encode()+b" -a "+self._algorithm.encode()+
            b" -o "+pool+b" -u "+worker+b" -p "+password+
            b" -t "+str(t).encode()+b" --cpu-priority "+str(pr).encode()
        )
        rendered=b"#!/bin/sh\n"+line+b"\n"
        self._atomic(p,rendered,p.stat().st_mode & 0o777)

    def restore(self,b,pre):
        p,resolved=self._target(b)
        if not isinstance(pre,dict) or pre.get("schema")!="hb-cpuminer-argv-prestate-v1":
            raise CpuminerArgvConfigError("prestate")
        if pre.get("target")!=resolved:
            raise CpuminerArgvConfigError("prestate_target")
        try: raw=bytes.fromhex(pre["bytes_hex"])
        except Exception as exc: raise CpuminerArgvConfigError("prestate_bytes") from exc
        if self._digest(raw)!=pre.get("sha256"):
            raise CpuminerArgvConfigError("prestate_digest")
        mode=pre.get("mode")
        if type(mode) is not int or mode & ~0o777:
            raise CpuminerArgvConfigError("prestate_mode")
        self._atomic(p,raw,mode)

    def verify_pre_state(self,b,pre):
        try:
            p,resolved=self._target(b)
            raw=p.read_bytes()
            return (
                pre.get("target")==resolved and
                pre.get("sha256")==self._digest(raw) and
                pre.get("bytes_hex")==raw.hex() and
                pre.get("mode")==p.stat().st_mode & 0o777
            )
        except (CpuminerArgvConfigError,AttributeError):
            return False
