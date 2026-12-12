import hashlib
from pathlib import Path
import pytest

from hashburst_node.cpuminer_argv_config import (
    CpuminerArgvConfig,
    CpuminerArgvConfigError,
)

BASE = (
    b"#!/bin/sh\n"
    b"exec /opt/cpuminer-opt-3.18.0/cpuminer "
    b"-a yescrypt -o stratum+tcp://pool.invalid:1234 "
    b"-u worker.identity -p SECRET_FIXTURE "
    b"-t 4 --cpu-priority 2\n"
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def binding(path):
    return {
        "adapter": "cpuminer-systemd-v1",
        "unit": "cpuminer.service",
        "launcher": str(path),
        "launcher_sha256": sha(BASE),
        "binary": "/opt/cpuminer-opt-3.18.0/cpuminer",
        "algorithm": "yescrypt",
        "pool_identity_sha256": sha(b"stratum+tcp://pool.invalid:1234"),
        "worker_identity_sha256": sha(b"worker.identity"),
    }


def target(tmp_path):
    p=tmp_path/"start.sh"
    p.write_bytes(BASE)
    p.chmod(0o700)
    return p


def test_parse_preserves_identity_and_exposes_only_allowed_tuning(tmp_path):
    p=target(tmp_path)
    c=CpuminerArgvConfig()
    state=c.capture(binding(p))
    assert state["algorithm"]=="yescrypt"
    assert state["tuning"]=={"threads":4,"cpu_priority":2}
    assert "SECRET_FIXTURE" not in repr(state)
    assert "pool.invalid" not in repr(state)
    assert "worker.identity" not in repr(state)


@pytest.mark.parametrize("changes",[
    {"pool":"evil.invalid"},
    {"worker":"other"},
    {"password":"x"},
    {"algorithm":"sha256d"},
    {"binary":"/tmp/x"},
    {"unit":"other.service"},
    {"command":"id"},
    {"url":"https://evil.invalid/x"},
])
def test_rejects_identity_command_path_and_url_changes(tmp_path,changes):
    p=target(tmp_path)
    with pytest.raises(CpuminerArgvConfigError):
        CpuminerArgvConfig().apply(binding(p),changes)


def test_allowed_render_changes_only_threads_and_priority(tmp_path):
    p=target(tmp_path)
    c=CpuminerArgvConfig()
    before=p.read_bytes()
    c.apply(binding(p),{"threads":6,"cpu_priority":3})
    after=p.read_bytes()
    assert after != before
    assert b"-t 6" in after
    assert b"--cpu-priority 3" in after
    for invariant in (
        b"/opt/cpuminer-opt-3.18.0/cpuminer",
        b"-a yescrypt",
        b"-o stratum+tcp://pool.invalid:1234",
        b"-u worker.identity",
        b"-p SECRET_FIXTURE",
    ):
        assert invariant in after


@pytest.mark.parametrize("changes",[
    {"threads":0},{"threads":257},{"threads":"8"},
    {"cpu_priority":-1},{"cpu_priority":6},{"cpu_priority":"2"},
    {},{"threads":4,"unknown":1},
])
def test_tuning_is_strictly_bounded(tmp_path,changes):
    p=target(tmp_path)
    with pytest.raises(CpuminerArgvConfigError):
        CpuminerArgvConfig().apply(binding(p),changes)


def test_target_is_binding_owned_not_caller_selected(tmp_path):
    p=target(tmp_path)
    other=tmp_path/"other.sh"; other.write_bytes(BASE)
    b=binding(p); b["launcher"]=str(other)
    with pytest.raises(CpuminerArgvConfigError):
        CpuminerArgvConfig(expected_launcher=str(p)).capture(b)


def test_symlink_target_rejected(tmp_path):
    p=target(tmp_path)
    link=tmp_path/"link.sh"; link.symlink_to(p)
    b=binding(p); b["launcher"]=str(link)
    with pytest.raises(CpuminerArgvConfigError):
        CpuminerArgvConfig().capture(b)


def test_atomic_replace_and_byte_exact_rollback(tmp_path):
    p=target(tmp_path)
    c=CpuminerArgvConfig()
    b=binding(p)
    pre=c.capture(b)
    raw=p.read_bytes()
    mode=p.stat().st_mode & 0o777
    c.apply(b,{"threads":8,"cpu_priority":1})
    assert p.read_bytes()!=raw
    c.restore(b,pre)
    assert p.read_bytes()==raw
    assert (p.stat().st_mode & 0o777)==mode
    assert c.verify_pre_state(b,pre) is True


def test_malformed_or_multicommand_launcher_rejected(tmp_path):
    p=target(tmp_path)
    for raw in (
        b"#!/bin/sh\ncpuminer -a yescrypt; id\n",
        b"#!/bin/sh\nexec cpuminer -a yescrypt && id\n",
        b"#!/bin/sh\n$(id)\n",
        b"#!/bin/sh\nexec cpuminer -a yescrypt\nid\n",
    ):
        p.write_bytes(raw)
        b=binding(p); b["launcher_sha256"]=sha(raw)
        with pytest.raises(CpuminerArgvConfigError):
            CpuminerArgvConfig().capture(b)
