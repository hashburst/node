import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools"))
import build_v021_final as builder
import verify_v021_signature as verifier

def test_final_builder(tmp_path, monkeypatch):
    repo=tmp_path/"repo"
    repo.mkdir()
    monkeypatch.chdir(repo)
    def git(*args):
        return subprocess.check_output(["git",*args],cwd=repo).decode().strip()
    git("init")
    git("config","user.email","fixture@example.invalid")
    git("config","user.name","Fixture")
    for d in ("src","config","schemas","release","packaging"):
        (repo/d).mkdir()
        (repo/d/"fixture.txt").write_text(d)
    (repo/"hb_node.py").write_text("# fixture")
    policy=dict(schema="hashburst-node-production-policy-v1",release="v0.2.1",
                release_status="candidate",capability_validated=False,
                public_distribution_authorized=False,production_apply_eligible=False,
                automatic_production_apply=False,r6h_decision="PROMOTE")
    p=repo/"release/production-policy-v0.2.1.json"
    p.write_text(json.dumps(policy))
    git("add",".")
    git("commit","-m","candidate")
    with pytest.raises(ValueError):
        builder.build(git("rev-parse","HEAD"),tmp_path/"rejected")
    assert not (tmp_path/"rejected").exists()
    policy.update(release_status="accepted",capability_validated=True,public_distribution_authorized=True)
    p.write_text(json.dumps(policy))
    git("add",".")
    git("commit","-m","accepted fixture")
    commit=git("rev-parse","HEAD")
    out=tmp_path/"dist"
    builder.build(commit,out)
    other=tmp_path/"dist2"
    builder.build(commit,other)
    assert {p.name:p.read_bytes() for p in out.iterdir()} == {p.name:p.read_bytes() for p in other.iterdir()}
    key=Ed25519PrivateKey.generate()
    pub=key.public_key()
    der=pub.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
    monkeypatch.setattr(verifier,"PIN",hashlib.sha256(der).hexdigest())
    (out/"hashburst-release-ed25519-public.pem").write_bytes(pub.public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
    (out/"release-payload.sig").write_bytes(key.sign((out/"release-payload.json").read_bytes()))
    assert verifier.verify(out,commit)["source_commit"] == commit
    (out/"manifest.json").write_text("{}")
    with pytest.raises(ValueError):
        verifier.verify(out,commit)
