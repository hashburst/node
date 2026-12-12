import hashlib, json
from pathlib import Path
import pytest

from hashburst_node.cpuminer_systemd_provider import CpuminerSystemdProvider, CpuminerProviderError

def h(x): return hashlib.sha256(x).hexdigest()

def fixture(tmp_path):
    root=tmp_path/"runtime"; root.mkdir()
    binary=root/"cpuminer"; binary.write_bytes(b"ELF-FAKE-CPUMINER\n")
    launcher=root/"start.sh"
    launcher.write_bytes(b"#!/bin/sh\nexec ./cpuminer -a yescrypt\n")
    state=root/"profile.json"
    a={"profile":"A","algorithm":"yescrypt","threads":2}
    b={"profile":"B","algorithm":"yescrypt","threads":3}
    state.write_text(json.dumps(a,sort_keys=True,separators=(",",":"))+"\n")
    binding={
      "schema":"hb-cpuminer-systemd-binding-v1",
      "binding_id":"fixture-binding",
      "node_id":"fixture-node",
      "worker_id":"fixture-worker",
      "adapter":"cpuminer-systemd-v1",
      "unit":"cpuminer.service",
      "launcher":str(launcher),
      "launcher_sha256":h(launcher.read_bytes()),
      "binary":str(binary),
      "binary_sha256":h(binary.read_bytes()),
      "algorithm":"yescrypt",
      "pool_identity_sha256":"1"*64,
      "worker_identity_sha256":"2"*64,
      "target":str(state),
      "allowed_profiles":{"A":{"document":a},"B":{"document":b}},
    }
    return binding,state,a,b

def test_capture_apply_verify_restore_byte_exact(tmp_path):
    b,t,a,target=fixture(tmp_path); p=CpuminerSystemdProvider()
    before=t.read_bytes()
    snap=p.capture_state(b)
    assert snap["bytes_hex"]==before.hex()
    p.apply_transient(b,"B")
    assert p.verify_state(b,"B") is True
    p.restore(b,snap)
    assert p.verify_pre_state(b,snap) is True
    assert t.read_bytes()==before

@pytest.mark.parametrize("field",["launcher_sha256","binary_sha256"])
def test_file_hash_bindings_reject_mismatch(tmp_path,field):
    b,_,_,_=fixture(tmp_path); b[field]="0"*64
    with pytest.raises(CpuminerProviderError): CpuminerSystemdProvider().capture_state(b)

@pytest.mark.parametrize("field",["pool_identity_sha256","worker_identity_sha256"])
@pytest.mark.parametrize("bad",["", "0"*63, "g"*64])
def test_identity_commitments_require_canonical_sha256(tmp_path,field,bad):
    b,_,_,_=fixture(tmp_path); b[field]=bad
    with pytest.raises(CpuminerProviderError): CpuminerSystemdProvider().capture_state(b)

def test_identity_commitments_are_opaque_not_secret_material(tmp_path):
    b,_,_,_=fixture(tmp_path)
    snap=CpuminerSystemdProvider().capture_state(b)
    assert snap["adapter"]=="cpuminer-systemd-v1"
    forbidden={"pool","pool_url","url","wallet","user","username","password","pass","token","secret"}
    assert not (forbidden & set(b))

def test_rejects_wrong_adapter(tmp_path):
    b,_,_,_=fixture(tmp_path); b["adapter"]="rainbowminer-command-v1"
    with pytest.raises(CpuminerProviderError): CpuminerSystemdProvider().capture_state(b)

def test_rejects_symlink_target(tmp_path):
    b,t,_,_=fixture(tmp_path); link=tmp_path/"link"; link.symlink_to(t); b["target"]=str(link)
    with pytest.raises(CpuminerProviderError): CpuminerSystemdProvider().capture_state(b)

def test_rejects_profile_algorithm_change(tmp_path):
    b,_,_,_=fixture(tmp_path)
    b["allowed_profiles"]["B"]["document"]["algorithm"]="sha256d"
    with pytest.raises(CpuminerProviderError): CpuminerSystemdProvider().apply_transient(b,"B")

def test_binding_has_no_controller_command_surface(tmp_path):
    b,_,_,_=fixture(tmp_path)
    forbidden={"command","argv","shell","script","url","executable","exec","endpoint"}
    assert not (forbidden & set(b))
