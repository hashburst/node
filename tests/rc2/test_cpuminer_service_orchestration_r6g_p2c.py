import copy, hashlib, json
from pathlib import Path
import pytest

from hashburst_node.cpuminer_systemd_provider import CpuminerSystemdProvider
from hashburst_node.cpuminer_service_orchestration import (
    CpuminerServiceOrchestrator, CpuminerOrchestrationError
)

def h(b): return hashlib.sha256(b).hexdigest()

class FakeServiceController:
    """No OS calls. Records typed service operations only."""
    def __init__(self):
        self.calls=[]
        self.active=True
        self.fail_restart=False
        self.fail_verify=False
        self.fail_verify_once=False
        self.fail_rollback_restart=False
        self._restart_count=0
        self._verify_count=0

    def restart_cpuminer(self):
        self.calls.append(("restart_cpuminer",))
        self._restart_count += 1
        if self.fail_restart and self._restart_count == 1:
            raise RuntimeError("restart failed")
        if self.fail_rollback_restart and self._restart_count >= 2:
            raise RuntimeError("rollback restart failed")
        self.active=True

    def verify_cpuminer(self, expected):
        self.calls.append(("verify_cpuminer", expected["unit"], expected["launcher_sha256"], expected["binary_sha256"]))
        self._verify_count += 1
        if self.fail_verify:
            return False
        if self.fail_verify_once and self._verify_count == 1:
            return False
        return self.active

def fixture(tmp_path):
    root=tmp_path/"runtime"; root.mkdir()
    binary=root/"cpuminer"; binary.write_bytes(b"ELF-FAKE-CPUMINER\n")
    launcher=root/"start.sh"; launcher.write_bytes(b"#!/bin/sh\nexec ./cpuminer -a yescrypt\n")
    target=root/"profile.json"
    A={"profile":"A","algorithm":"yescrypt","threads":2}
    B={"profile":"B","algorithm":"yescrypt","threads":3}
    target.write_text(json.dumps(A,sort_keys=True,separators=(",",":"))+"\n")
    binding={
      "schema":"hb-cpuminer-systemd-binding-v1",
      "binding_id":"fixture-binding",
      "node_id":"fixture-node",
      "worker_id":"sha256:"+"2"*64,
      "adapter":"cpuminer-systemd-v1",
      "unit":"cpuminer.service",
      "unit_file":str(root/"cpuminer.service"),
      "unit_file_sha256":"3"*64,
      "launcher":str(launcher),
      "launcher_sha256":h(launcher.read_bytes()),
      "binary":str(binary),
      "binary_sha256":h(binary.read_bytes()),
      "algorithm":"yescrypt",
      "pool_identity_sha256":"1"*64,
      "worker_identity_sha256":"2"*64,
      "target":str(target),
      "allowed_profiles":{"A":{"document":A},"B":{"document":B}},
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
    return binding,seal,target

def run(tmp_path, mutate=None, controller=None):
    binding,seal,target=fixture(tmp_path)
    if mutate: mutate(binding,seal)
    c=controller or FakeServiceController()
    o=CpuminerServiceOrchestrator(CpuminerSystemdProvider(),c)
    before=target.read_bytes()
    result=o.apply_and_restart(binding,seal,"B")
    return result,c,target,before

def test_success_typed_restart_and_verify(tmp_path):
    result,c,target,before=run(tmp_path)
    assert result["outcome"]=="committed"
    assert [x[0] for x in c.calls]==["restart_cpuminer","verify_cpuminer"]
    assert json.loads(target.read_text())["profile"]=="B"

@pytest.mark.parametrize("field",["launcher_sha256","binary_sha256","pool_identity_sha256","worker_identity_sha256","algorithm"])
def test_identity_drift_zero_side_effects(tmp_path,field):
    binding,seal,target=fixture(tmp_path)
    seal[field] = ("0"*64 if field!="algorithm" else "sha256d")
    c=FakeServiceController()
    before=target.read_bytes()
    with pytest.raises(CpuminerOrchestrationError):
        CpuminerServiceOrchestrator(CpuminerSystemdProvider(),c).apply_and_restart(binding,seal,"B")
    assert c.calls==[]
    assert target.read_bytes()==before

def test_wrong_unit_zero_side_effects(tmp_path):
    binding,seal,target=fixture(tmp_path); binding["unit"]="other.service"
    c=FakeServiceController(); before=target.read_bytes()
    with pytest.raises(CpuminerOrchestrationError):
        CpuminerServiceOrchestrator(CpuminerSystemdProvider(),c).apply_and_restart(binding,seal,"B")
    assert c.calls==[] and target.read_bytes()==before

def test_restart_failure_rolls_back_bytes_and_restarts_baseline(tmp_path):
    binding,seal,target=fixture(tmp_path); c=FakeServiceController(); c.fail_restart=True
    before=target.read_bytes()
    with pytest.raises(CpuminerOrchestrationError,match="rolled_back"):
        CpuminerServiceOrchestrator(CpuminerSystemdProvider(),c).apply_and_restart(binding,seal,"B")
    assert target.read_bytes()==before
    assert [x[0] for x in c.calls]==["restart_cpuminer","restart_cpuminer","verify_cpuminer"]

def test_post_restart_verify_failure_rolls_back(tmp_path):
    binding,seal,target=fixture(tmp_path); c=FakeServiceController(); c.fail_verify_once=True
    before=target.read_bytes()
    with pytest.raises(CpuminerOrchestrationError,match="rolled_back"):
        CpuminerServiceOrchestrator(CpuminerSystemdProvider(),c).apply_and_restart(binding,seal,"B")
    assert target.read_bytes()==before
    assert [x[0] for x in c.calls]==["restart_cpuminer","verify_cpuminer","restart_cpuminer","verify_cpuminer"]

def test_rollback_restart_failure_is_explicit(tmp_path):
    binding,seal,target=fixture(tmp_path); c=FakeServiceController()
    c.fail_verify=True; c.fail_rollback_restart=True
    before=target.read_bytes()
    with pytest.raises(CpuminerOrchestrationError,match="rollback_failed"):
        CpuminerServiceOrchestrator(CpuminerSystemdProvider(),c).apply_and_restart(binding,seal,"B")
    assert target.read_bytes()==before

def test_requires_explicit_canary_authorization(tmp_path):
    binding,seal,target=fixture(tmp_path); binding["canary_authorized"]=False
    c=FakeServiceController(); before=target.read_bytes()
    with pytest.raises(CpuminerOrchestrationError):
        CpuminerServiceOrchestrator(CpuminerSystemdProvider(),c).apply_and_restart(binding,seal,"B")
    assert c.calls==[] and target.read_bytes()==before

def test_controller_surface_is_typed_not_generic(tmp_path):
    c=FakeServiceController()
    assert hasattr(c,"restart_cpuminer") and hasattr(c,"verify_cpuminer")
    for x in ("run","exec","execute","shell","command","restart_service"):
        assert not hasattr(c,x)
