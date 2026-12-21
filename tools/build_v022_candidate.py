#!/usr/bin/env python3
"""Build a version-distinct unsigned Node candidate from an exact Git object.

Uses the same git archive, manifest, file SBOM and provenance contract as
build_v021_candidate; only current release policy/scripts are packaged.
Never creates a release-payload, signature or distribution authorization.
"""
import argparse
import json
from pathlib import Path

from build_v021_candidate import git, digest

VERSION = "v0.2.2"
NAME = "HashBurst-Node-v0.2.2-candidate.tar.gz"
POLICY = "release/production-policy-v0.2.2.json"
PATHS = ("hb_node.py", "src", "config", "schemas", POLICY,
         "packaging/install-v0.2.2.sh", "packaging/rollback-v0.2.2.sh")
REQUIRED_POLICY = {
    "schema": "hashburst-node-production-policy-v1",
    "release": VERSION, "predecessor": "v0.2.1", "release_status": "candidate",
    "r6h_decision": "HOLD", "capability_validated": False,
    "production_apply_eligible": False, "automatic_production_apply": False,
    "public_distribution_authorized": False, "publication_requires_verified_signature": True,
}


def build(commit, out):
    if len(commit) != 40 or git("rev-parse", commit+"^{commit}").decode().strip() != commit:
        raise ValueError("full source commit required")
    policy = json.loads(git("show", commit+":"+POLICY))
    for k, v in REQUIRED_POLICY.items():
        if type(policy.get(k)) is not type(v) or policy[k] != v:
            raise ValueError("candidate policy rejected: "+k)
    if git("show", commit+":src/hashburst_node/__init__.py").decode().strip() != '__version__ = "0.2.2"':
        raise ValueError("candidate version mismatch")
    components = []
    for record in git("ls-tree", "-r", "-z", commit, "--", *PATHS).split(b"\0"):
        if not record:
            continue
        meta, filename = record.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        if kind != "blob" or mode not in ("100644", "100755"):
            raise ValueError("unsupported packaged entry")
        name = filename.decode()
        components.append({"type":"file", "name":name, "bom-ref":name,
                           "hashes":[{"alg":"SHA-256","content":digest(git("cat-file","blob",oid))}]})
    inventory = {c["name"] for c in components}
    if not all(any(p == x or x.startswith(p+"/") for x in inventory) for p in PATHS):
        raise ValueError("candidate inventory incomplete")
    archive = git("archive","--format=tar.gz","--prefix=HashBurst-Node-v0.2.2/",commit,"--",*PATHS)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    (out/NAME).write_bytes(archive)
    def write(name,obj):
        (out/name).write_text(json.dumps(obj,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    write("manifest.json", {"schema":"hashburst-node-candidate-manifest-v1",
          "release":VERSION,"source_commit":commit,"artifact":NAME,"sha256":digest(archive),
          "size":len(archive),"signed":False,"public_distribution_authorized":False,
          "automatic_production_apply":False})
    write("sbom.cdx.json", {"bomFormat":"CycloneDX","specVersion":"1.5","version":1,
          "metadata":{"component":{"type":"application","name":"hashburst-node","version":"0.2.2"},
                      "properties":[{"name":"hashburst:scope","value":"packaged source files; external runtime dependencies not inventoried"}]},
          "components":components})
    write("provenance.json", {"schema":"hashburst-node-candidate-provenance-v1",
          "source_repository":"https://github.com/hashburst/node","source_commit":commit,
          "source_tree":git("rev-parse",commit+"^{tree}").decode().strip(),
          "builder":"tools/build_v022_candidate.py","artifact_sha256":digest(archive),
          "sbom_sha256":digest((out/"sbom.cdx.json").read_bytes()),"signed":False})
    (out/"SHA256SUMS").write_text("".join(digest(p.read_bytes())+"  "+p.name+"\n" for p in sorted(out.iterdir())))
    print("NODE_V022_UNSIGNED_CANDIDATE_BUILT=YES")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit",required=True)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    build(a.commit,a.out)
