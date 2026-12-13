#!/usr/bin/env python3
"""Build a signable release from an accepted committed policy. Never sign or publish."""
import argparse
import hashlib
import json
from pathlib import Path
from build_v021_candidate import git, digest

def build(commit, out):
    if git("rev-parse", commit + "^{commit}").decode().strip() != commit:
        raise ValueError("full source commit required")
    policy = json.loads(git("show", commit + ":release/production-policy-v0.2.1.json"))
    required = dict(schema="hashburst-node-production-policy-v1", release="v0.2.1",
                    release_status="accepted", capability_validated=True,
                    public_distribution_authorized=True, production_apply_eligible=False,
                    automatic_production_apply=False, r6h_decision="PROMOTE")
    for k,v in required.items():
        if type(policy.get(k)) is not type(v) or policy[k] != v:
            raise ValueError("release policy rejected: " + k)
    paths = ["hb_node.py", "src", "config", "schemas", "release", "packaging"]
    archive = git("archive", "--format=tar.gz", "--prefix=HashBurst-Node-v0.2.1/", commit, "--", *paths)
    out.mkdir(parents=True, exist_ok=False)
    name = "HashBurst-Node-v0.2.1.tar.gz"
    (out/name).write_bytes(archive)
    def write(name, obj):
        (out/name).write_text(json.dumps(obj, sort_keys=True, indent=2)+"\n", encoding="utf-8")
    components = []
    for entry in git("ls-tree","-r","-z",commit,"--",*paths).split(b"\0"):
        if not entry:
            continue
        meta, filename = entry.split(b"\t",1)
        mode, kind, oid = meta.decode().split()
        if kind != "blob" or mode not in ("100644","100755"):
            raise ValueError("unsupported packaged entry")
        filename = filename.decode()
        components.append({"type":"file","name":filename,"bom-ref":filename,
                           "hashes":[{"alg":"SHA-256","content":digest(git("cat-file","blob",oid))}]})
    write("sbom.cdx.json", {"bomFormat":"CycloneDX","specVersion":"1.5","version":1,
          "metadata":{"component":{"type":"application","name":"hashburst-node","version":"0.2.1"},
                      "properties":[{"name":"hashburst:scope","value":"packaged source files; external dependencies not inventoried"}]},
          "components":components})
    write("manifest.json", {"schema":"hashburst-node-release-manifest-v1","release":"v0.2.1",
          "source_commit":commit,"artifact":name,"sha256":digest(archive),"size":len(archive),
          "signature_required":True,"automatic_production_apply":False})
    write("provenance.json", {"schema":"hashburst-node-release-provenance-v1",
          "source_repository":"https://github.com/hashburst/node","source_commit":commit,
          "source_tree":git("rev-parse",commit+"^{tree}").decode().strip(),
          "builder":"tools/build_v021_final.py","artifact_sha256":digest(archive),
          "sbom_sha256":digest((out/"sbom.cdx.json").read_bytes()),"signature_required":True})
    assets = {n:digest((out/n).read_bytes()) for n in (name,"manifest.json","sbom.cdx.json","provenance.json")}
    write("release-payload.json", {"schema":"hashburst-node-v021-signed-release-v1",
          "release":"v0.2.1","source_commit":commit,"automatic_production_apply":False,
          "public_distribution_authorized":True,"assets":assets})
    (out/"SHA256SUMS").write_text("".join(digest(p.read_bytes())+"  "+p.name+"\n" for p in sorted(out.iterdir())))
    print("NODE_V021_SIGNABLE_PACKAGE_BUILT=YES")

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--commit",required=True)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    build(a.commit,a.out)
