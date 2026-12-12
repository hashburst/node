import json
from pathlib import Path
from types import SimpleNamespace

from hashburst_node.cpuminer_systemd_provider import CpuminerSystemdProvider
from hashburst_node.cpuminer_service_orchestration import CpuminerServiceOrchestrator
from hashburst_node.cpuminer_systemd_controller import CpuminerSystemdController
from hashburst_node.cpuminer_permanent_apply_provider import CpuminerPermanentApplyProvider


def sha(raw):
    import hashlib
    return hashlib.sha256(raw).hexdigest()


class FakeRunner:
    def __init__(self, fail_verify=False):
        self.calls=[]
        self.fail_verify=fail_verify
    def __call__(self, argv, **kw):
        self.calls.append(tuple(argv))
        if argv[1] == "restart":
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        if argv[1] == "is-active":
            if self.fail_verify:
                return SimpleNamespace(returncode=1, stdout="inactive\n", stderr="")
            return SimpleNamespace(returncode=0, stdout="active\n", stderr="")
        if argv[1] == "show":
            return SimpleNamespace(returncode=0, stdout="123\n", stderr="")
        raise AssertionError("unexpected argv")


def fixture(tmp_path):
    launcher=tmp_path/"start.sh"; launcher.write_bytes(b"#!/bin/sh\nexit 0\n")
    binary=tmp_path/"cpuminer"; binary.write_bytes(b"fake-binary\n")
    target=tmp_path/"state.json"
    baseline={"profile":"baseline","algorithm":"yescrypt","threads":1}
    target.write_text(json.dumps(baseline,sort_keys=True,separators=(",",":"))+"\n")
    binding={
      "schema":"hb-cpuminer-systemd-binding-v1",
      "adapter":"cpuminer-systemd-v1",
      "binding_id":"b1","node_id":"n1","worker_id":"w1",
      "unit":"cpuminer.service",
      "launcher":str(launcher),"launcher_sha256":sha(launcher.read_bytes()),
      "binary":str(binary),"binary_sha256":sha(binary.read_bytes()),
      "algorithm":"yescrypt",
      "pool_identity_sha256":"a"*64,
      "worker_identity_sha256":"b"*64,
      "target":str(target),
      "allowed_profiles":{
        "baseline":{"document":baseline},
        "candidate":{"document":{"profile":"candidate","algorithm":"yescrypt","threads":2}},
      },
      "canary_authorized":True,
      "production_apply_authorized":False,
    }
    seal={
      "schema":"hb-cpuminer-orchestration-seal-v1",
      "unit":"cpuminer.service",
      "launcher_sha256":binding["launcher_sha256"],
      "binary_sha256":binding["binary_sha256"],
      "pool_identity_sha256":binding["pool_identity_sha256"],
      "worker_identity_sha256":binding["worker_identity_sha256"],
      "algorithm":"yescrypt",
    }
    return binding,seal,target,baseline


def composite(tmp_path, fail_verify=False):
    binding,seal,target,baseline=fixture(tmp_path)
    local=CpuminerSystemdProvider()
    runner=FakeRunner(fail_verify=fail_verify)
    controller=CpuminerSystemdController(
      runner=runner,
      expected_launcher_sha256=binding["launcher_sha256"],
      expected_binary_sha256=binding["binary_sha256"],
    )
    orch=CpuminerServiceOrchestrator(local,controller)
    provider=CpuminerPermanentApplyProvider(local,orch,seal)
    return provider,binding,target,baseline,runner


def test_exact_five_method_interface_and_adapter(tmp_path):
    p,b,t,base,r=composite(tmp_path)
    assert p.adapter=="cpuminer-systemd-v1"
    for name in ("capture_state","apply_transient","verify_state","restore","verify_pre_state"):
        assert callable(getattr(p,name,None))


def test_apply_routes_through_typed_restart_and_verify(tmp_path):
    p,b,t,base,r=composite(tmp_path)
    pre=p.capture_state(b)
    p.apply_transient(b,"candidate")
    assert p.verify_state(b,"candidate") is True
    assert ("/usr/bin/systemctl","restart","cpuminer.service") in r.calls
    assert ("/usr/bin/systemctl","is-active","cpuminer.service") in r.calls
    assert json.loads(t.read_text())["profile"]=="candidate"
    p.restore(b,pre)
    assert p.verify_pre_state(b,pre) is True


def test_failed_service_verification_rolls_back_before_error(tmp_path):
    p,b,t,base,r=composite(tmp_path,fail_verify=True)
    pre=p.capture_state(b)
    try:
        p.apply_transient(b,"candidate")
    except Exception:
        pass
    else:
        raise AssertionError("expected orchestration failure")
    assert p.verify_pre_state(b,pre) is True
    assert json.loads(t.read_text())==base


def test_no_generic_command_surface(tmp_path):
    p,b,t,base,r=composite(tmp_path)
    for forbidden in ("run","exec","shell","command","url","service_name"):
        assert not hasattr(p,forbidden)
