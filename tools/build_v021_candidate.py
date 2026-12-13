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
    entries = git("ls-tree", "-r", "-z", commit, "--", *paths).split(b"\0")
    components = []
    for entry in entries:
        if not entry:
            continue
        meta, filename = entry.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        if kind != "blob":
            raise SystemExit("unsupported source tree entry")
        name_path = filename.decode("utf-8")
        components.append({"type": "file", "name": name_path, "bom-ref": name_path,
                           "hashes": [{"alg": "SHA-256", "content": digest(git("cat-file", "blob", oid))}]})
    sbom = {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
            "metadata": {"component": {"type": "application", "name": "hashburst-node", "version": "0.2.1"},
                         "properties": [{"name": "hashburst:scope", "value": "packaged source files; external runtime dependencies not inventoried"}]},
            "components": components}
    (args.out / "sbom.cdx.json").write_text(json.dumps(sbom, indent=2, sort_keys=True) + "\n")
    provenance = {"schema": "hashburst-node-candidate-provenance-v1", "source_repository": "https://github.com/hashburst/node",
                  "source_commit": commit, "source_tree": git("rev-parse", commit + "^{tree}").decode().strip(),
                  "builder": "tools/build_v021_candidate.py", "artifact_sha256": digest(archive),
                  "sbom_sha256": digest((args.out / "sbom.cdx.json").read_bytes()), "signed": False}
    (args.out / "provenance.json").write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n")
    files = sorted(p for p in args.out.iterdir() if p.name != "SHA256SUMS")
    (args.out / "SHA256SUMS").write_text("".join(digest(p.read_bytes()) + "  " + p.name + "\n" for p in files))
    print("NODE_V021_UNSIGNED_CANDIDATE_BUILT=YES")

if __name__ == "__main__":
    main()
