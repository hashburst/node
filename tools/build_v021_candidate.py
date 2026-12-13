#!/usr/bin/env python3
"""Build unsigned candidate from an exact committed tree, never publish."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

def git(*args):
    return subprocess.check_output(["git", *args])

def digest(data):
    return hashlib.sha256(data).hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--commit", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    commit = git("rev-parse", args.commit + "^{commit}").decode().strip()
    if commit != args.commit:
        raise SystemExit("full commit SHA required")
    policy = json.loads(git("show", commit + ":release/production-policy-v0.2.1.json"))
    if policy["release"] != "v0.2.1" or policy["release_status"] != "candidate" or policy["public_distribution_authorized"] is not False or policy["automatic_production_apply"] is not False:
        raise SystemExit("candidate policy rejected")
    paths = ["hb_node.py", "src", "config", "schemas", "release", "packaging"]
    archive = git("archive", "--format=tar.gz", "--prefix=HashBurst-Node-v0.2.1/", commit, "--", *paths)
    args.out.mkdir(parents=True, exist_ok=False)
    name = "HashBurst-Node-v0.2.1-candidate.tar.gz"
    (args.out / name).write_bytes(archive)
    manifest = {"schema": "hashburst-node-candidate-manifest-v1", "release": "v0.2.1", "source_commit": commit, "artifact": name, "sha256": digest(archive), "size": len(archive), "signed": False, "public_distribution_authorized": False}
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    (args.out / "SHA256SUMS").write_text(digest(archive) + "  " + name + "\n")
    print("NODE_V021_UNSIGNED_CANDIDATE_BUILT=YES")

if __name__ == "__main__":
    main()
