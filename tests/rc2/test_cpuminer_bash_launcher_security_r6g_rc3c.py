import hashlib
from pathlib import Path
import pytest

from hashburst_node.cpuminer_bash_argv_config import (
    CpuminerBashArgvConfig,
    CpuminerBashArgvConfigError,
)

BASE = (
    b"#!/bin/bash\n"
    b"cd /opt/cpuminer-opt-3.18.0\n"
    b"\n"
    b"./cpuminer -a yescrypt \\\n"
    b"  -o stratum+tcp://pool.invalid:1234 \\\n"
    b"  -u worker.redacted \\\n"
    b"  -p=REDACTED_SECRET\n"
)

def target(tmp_path, raw=BASE):
    p=tmp_path/"start.sh"
    p.write_bytes(raw)
    p.chmod(0o700)
    return p

def binding(p):
    return {"launcher":str(p),"algorithm":"yescrypt"}

def editor(p):
    return CpuminerBashArgvConfig(expected_launcher=str(p))

@pytest.mark.parametrize("needle",[
    b"; id", b" && id", b" | id", b"$(id)", b"`id`",
    b" > /tmp/x", b" < /tmp/x", b"${HOME}", b"$HOME",
])
def test_rejects_shell_metacharacters_and_expansion(tmp_path, needle):
    raw=BASE.replace(b"REDACTED_SECRET", b"REDACTED_SECRET"+needle)
    p=target(tmp_path,raw)
    with pytest.raises(CpuminerBashArgvConfigError):
        editor(p).capture(binding(p))

@pytest.mark.parametrize("raw",[
    BASE.replace(b"#!/bin/bash",b"#!/bin/sh"),
    BASE.replace(b"cd /opt/cpuminer-opt-3.18.0",b"cd /tmp"),
    BASE.replace(b"./cpuminer",b"/tmp/cpuminer"),
    BASE.replace(b"-a yescrypt",b"-a sha256d"),
    BASE.replace(b"-o stratum+tcp://pool.invalid:1234",b"-o stratum+tcp://other.invalid:9"),
    BASE.replace(b"-u worker.redacted",b"-u other.worker"),
    BASE+b"id\n",
])
def test_modified_shape_is_not_equivalent_to_pinned_fixture(tmp_path,raw):
    p=target(tmp_path,raw)
    c=editor(p)
    # Shape parser may accept different literal pool/worker values because those
    # are opaque identity fields; it must never accept command/path/algorithm
    # changes or extra commands. Identity preservation is tested across apply.
    if b"other.invalid" in raw or b"other.worker" in raw:
        before=p.read_bytes()
        c.apply(binding(p),{"threads":2})
        after=p.read_bytes()
        invariant = (
            b"stratum+tcp://other.invalid:9" if b"other.invalid" in raw
            else b"other.worker"
        )
        assert invariant in after
        assert before != after
    else:
        with pytest.raises(CpuminerBashArgvConfigError):
            c.capture(binding(p))

@pytest.mark.parametrize("changes",[
    {}, {"threads":0}, {"threads":257}, {"threads":"2"},
    {"cpu_priority":-1}, {"cpu_priority":6}, {"cpu_priority":"1"},
    {"pool":"x"}, {"worker":"x"}, {"password":"x"},
    {"algorithm":"x"}, {"binary":"x"}, {"command":"id"},
    {"threads":2,"unknown":1},
])
def test_only_bounded_tuning_is_allowed(tmp_path,changes):
    p=target(tmp_path)
    with pytest.raises(CpuminerBashArgvConfigError):
        editor(p).apply(binding(p),changes)

def test_public_prestate_contains_no_sensitive_material(tmp_path):
    p=target(tmp_path)
    state=editor(p).capture(binding(p))
    r=repr(state)
    for forbidden in (
        "pool.invalid","worker.redacted","REDACTED_SECRET",
        "_opaque_bytes","password","worker","pool",
    ):
        assert forbidden not in r

def test_apply_preserves_identity_and_changes_only_tuning(tmp_path):
    p=target(tmp_path)
    c=editor(p)
    c.apply(binding(p),{"threads":7,"cpu_priority":3})
    raw=p.read_bytes()
    assert b"-t 7" in raw
    assert b"--cpu-priority 3" in raw
    for invariant in (
        b"cd /opt/cpuminer-opt-3.18.0",
        b"./cpuminer -a yescrypt",
        b"-o stratum+tcp://pool.invalid:1234",
        b"-u worker.redacted",
        b"-p=REDACTED_SECRET",
    ):
        assert invariant in raw

def test_byte_exact_rollback_and_mode_restore(tmp_path):
    p=target(tmp_path)
    p.chmod(0o750)
    c=editor(p)
    before=p.read_bytes()
    before_sha=hashlib.sha256(before).hexdigest()
    before_mode=p.stat().st_mode & 0o777
    pre=c.capture(binding(p))
    assert pre["sha256"]==before_sha
    c.apply(binding(p),{"threads":8,"cpu_priority":1})
    assert p.read_bytes()!=before
    c.restore(binding(p),pre)
    assert p.read_bytes()==before
    assert hashlib.sha256(p.read_bytes()).hexdigest()==before_sha
    assert (p.stat().st_mode & 0o777)==before_mode

def test_prestate_cannot_be_replayed_in_different_editor_instance(tmp_path):
    p=target(tmp_path)
    c1=editor(p)
    pre=c1.capture(binding(p))
    c1.apply(binding(p),{"threads":2})
    c2=editor(p)
    with pytest.raises(CpuminerBashArgvConfigError,match="protected_prestate_missing"):
        c2.restore(binding(p),pre)

def test_symlink_target_rejected(tmp_path):
    p=target(tmp_path)
    link=tmp_path/"link.sh"
    link.symlink_to(p)
    with pytest.raises(CpuminerBashArgvConfigError):
        CpuminerBashArgvConfig().capture(binding(link))
