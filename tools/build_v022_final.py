#!/usr/bin/env python3
"""Build a signable v0.2.2 package only from an accepted committed policy.

No signing or distribution. Refuse candidate/HOLD policy and bind executable
package bytes to the accepted candidate commit. The approval workflow must
independently verify the referenced actual CI and authorization.
"""
import argparse
import json
import re
from pathlib import Path
from build_v021_candidate import git, digest
from build_v022_candidate import VERSION, POLICY, PATHS, REQUIRED_POLICY

NAME="HashBurst-Node-v0.2.2.tar.gz"
REQUIRED=dict(REQUIRED_POLICY, release_status="accepted", capability_validated=True,
              public_distribution_authorized=True, r6h_decision="PROMOTE")


def build(commit, out):
    if not re.fullmatch(r"[0-9a-f]{40}",commit) or git("rev-parse",commit+"^{commit}").decode().strip()!=commit:
        raise ValueError("full source commit required")
    policy=json.loads(git("show",commit+":"+POLICY))
    for k,v in REQUIRED.items():
        if type(policy.get(k)) is not type(v) or policy[k]!=v:
            raise ValueError("release policy rejected: "+k)
    evidence=policy.get("acceptance_evidence",{})
    prior=evidence.get("candidate_source_commit","")
    run=evidence.get("candidate_workflow_run")
    if (not re.fullmatch(r"[0-9a-f]{40}",prior) or type(run) is not int or run<=0
        or type(evidence.get("distribution_approval")) is not str
        or not evidence["distribution_approval"].strip()):
        raise ValueError("accepted candidate and distribution approval evidence required")
    if git("rev-parse",prior+"^{commit}").decode().strip()!=prior or git("merge-base",prior,commit).decode().strip()!=prior:
        raise ValueError("candidate not an ancestor")
    prior_policy=json.loads(git("show",prior+":"+POLICY))
    for k,v in REQUIRED_POLICY.items():
        if type(prior_policy.get(k)) is not type(v) or prior_policy[k]!=v:
            raise ValueError("candidate policy mismatch: "+k)
    if git("show",commit+":src/hashburst_node/__init__.py").decode().strip()!='__version__ = "0.2.2"':
        raise ValueError("release version mismatch")
    # Approval is not permission to change the tested executable package.
    immutable=[p for p in PATHS if p!=POLICY]
    if git("ls-tree","-r","-z",prior,"--",*immutable)!=git("ls-tree","-r","-z",commit,"--",*immutable):
        raise ValueError("release executable differs from accepted candidate")
    components=[]
    for record in git("ls-tree","-r","-z",commit,"--",*PATHS).split(b"\0"):
        if not record: continue
        meta, filename=record.split(b"\t",1)
        mode,kind,oid=meta.decode().split()
        if kind!="blob" or mode not in ("100644","100755"):
            raise ValueError("unsupported packaged entry")
        name=filename.decode()
        components.append({"type":"file","name":name,"bom-ref":name,
                           "hashes":[{"alg":"SHA-256","content":digest(git("cat-file","blob",oid))}]})
    inventory={c["name"] for c in components}
    if not all(any(p==x or x.startswith(p+"/") for x in inventory) for p in PATHS):
        raise ValueError("release inventory incomplete")
    archive=git("archive","--format=tar.gz","--prefix=HashBurst-Node-v0.2.2/",commit,"--",*PATHS)
    out=Path(out)
    out.mkdir(parents=True,exist_ok=False)
    (out/NAME).write_bytes(archive)
    def write(name,obj):
        (out/name).write_text(json.dumps(obj,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    write("sbom.cdx.json",{"bomFormat":"CycloneDX","specVersion":"1.5","version":1,
        "metadata":{"component":{"type":"application","name":"hashburst-node","version":"0.2.2"},
                    "properties":[{"name":"hashburst:scope","value":"packaged source files; external dependencies not inventoried"}]},
        "components":components})
    write("manifest.json",{"schema":"hashburst-node-release-manifest-v1","release":VERSION,
        "source_commit":commit,"artifact":NAME,"sha256":digest(archive),"size":len(archive),
        "signature_required":True,"automatic_production_apply":False})
    write("provenance.json",{"schema":"hashburst-node-release-provenance-v1",
        "source_repository":"https://github.com/hashburst/node","source_commit":commit,
        "source_tree":git("rev-parse",commit+"^{tree}").decode().strip(),
        "candidate_source_commit":prior,"candidate_workflow_run":run,
        "builder":"tools/build_v022_final.py","artifact_sha256":digest(archive),
        "sbom_sha256":digest((out/"sbom.cdx.json").read_bytes()),"signature_required":True})
    assets={n:digest((out/n).read_bytes()) for n in (NAME,"manifest.json","sbom.cdx.json","provenance.json")}
    write("release-payload.json",{"schema":"hashburst-node-v022-signed-release-v1",
        "release":VERSION,"source_commit":commit,"automatic_production_apply":False,
        "public_distribution_authorized":True,"assets":assets})
    (out/"SHA256SUMS").write_text("".join(digest(p.read_bytes())+"  "+p.name+"\n" for p in sorted(out.iterdir())))
    print("NODE_V022_SIGNABLE_PACKAGE_BUILT=YES")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit",required=True)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    build(a.commit,a.out)
