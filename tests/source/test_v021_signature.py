import hashlib
import importlib.util
import json
from pathlib import Path
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

spec = importlib.util.spec_from_file_location("verify_release", Path(__file__).resolve().parents[2] / "tools/verify_v021_signature.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def test_release_signature(tmp_path, monkeypatch):
    key = Ed25519PrivateKey.generate()
    pub = key.public_key()
    der = pub.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    (tmp_path / "hashburst-release-ed25519-public.pem").write_bytes(pub.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    assets = {}
    for name in m.REQUIRED:
        (tmp_path / name).write_bytes(name.encode())
        assets[name] = hashlib.sha256(name.encode()).hexdigest()
    commit = "a" * 40
    payload = {"schema": "hashburst-node-v021-signed-release-v1", "release": "v0.2.1", "source_commit": commit, "automatic_production_apply": False, "public_distribution_authorized": True, "assets": assets}
    raw = json.dumps(payload).encode()
    (tmp_path / "release-payload.json").write_bytes(raw)
    (tmp_path / "release-payload.sig").write_bytes(key.sign(raw))
    with pytest.raises(ValueError, match="untrusted release key"):
        m.verify(tmp_path, commit)
    monkeypatch.setattr(m, "PIN", hashlib.sha256(der).hexdigest())
    assert m.verify(tmp_path, commit) == payload
    with pytest.raises(ValueError, match="binding mismatch"):
        m.verify(tmp_path, "b" * 40)
    (tmp_path / "manifest.json").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="digest mismatch"):
        m.verify(tmp_path, commit)
