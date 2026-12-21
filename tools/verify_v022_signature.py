#!/usr/bin/env python3
"""Verify a detached release signature against the existing HashBurst trust anchor."""
import argparse
import hashlib
import json
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PIN = "6ab39d078a95644e8efc569c307a9c373723b871c771d9381440c79aa6b7e10d"
REQUIRED = {"HashBurst-Node-v0.2.2.tar.gz", "manifest.json", "sbom.cdx.json", "provenance.json"}

def verify(root, expected_commit):
    root = Path(root)
    for name in ("hashburst-release-ed25519-public.pem", "release-payload.json", "release-payload.sig"):
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("invalid signature sidecar")
    key = serialization.load_pem_public_key((root / "hashburst-release-ed25519-public.pem").read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("not Ed25519")
    der = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    if hashlib.sha256(der).hexdigest() != PIN:
        raise ValueError("untrusted release key")
    raw = (root / "release-payload.json").read_bytes()
    key.verify((root / "release-payload.sig").read_bytes(), raw)
    payload = json.loads(raw)
    if payload.get("schema") != "hashburst-node-v022-signed-release-v1" or payload.get("release") != "v0.2.2" or payload.get("source_commit") != expected_commit:
        raise ValueError("release binding mismatch")
    if len(expected_commit) != 40 or any(c not in "0123456789abcdef" for c in expected_commit):
        raise ValueError("full source commit required")
    if payload.get("automatic_production_apply") is not False or payload.get("public_distribution_authorized") is not True:
        raise ValueError("release policy mismatch")
    assets = payload["assets"]
    if set(assets) != REQUIRED:
        raise ValueError("asset inventory mismatch")
    for name, digest in assets.items():
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("invalid signed digest")
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("invalid asset")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("asset digest mismatch: " + name)
    return payload

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--directory", type=Path, required=True)
    p.add_argument("--commit", required=True)
    a = p.parse_args()
    verify(a.directory, a.commit)
    print("NODE_V022_ED25519_RELEASE_VERIFIED=PASS")
