#!/usr/bin/env python3
"""Real signed v0.2.1 -> unsigned v0.2.2 -> official rollback; disposable only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tarfile
import tempfile

INSTALLER = "1b202475eb3311c234784949c1d76adb42bf109e"
PREDECESSOR_DIGEST = "6c93aa38a4b41ab03734a82d3d28f385853b0a526f8656adca9c9e4d107eec8b"
ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = "HashBurst-Node-v0.2.2-candidate.tar.gz"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def extract(archive, target, prefix, sbom):
    inventory, seen, total = {}, set(), 0
    target.mkdir(mode=0o700)
    with tarfile.open(archive, "r:gz") as t:
        for item in t:
            p = Path(item.name)
            if (p.is_absolute() or ".." in p.parts or not p.parts
                or p.parts[0] != prefix or item.name in seen
                or not (item.isfile() or item.isdir()) or len(seen) >= 5000):
                raise ValueError("unsafe archive member")
            seen.add(item.name)
            total += item.size
            if total > 64*1024*1024:
                raise ValueError("archive size limit")
            dst = target/p
            if item.isdir():
                dst.mkdir(parents=True, exist_ok=True)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                b = t.extractfile(item).read()
                if len(b) != item.size:
                    raise ValueError("short archive member")
                with dst.open("xb") as f:
                    f.write(b)
                dst.chmod(0o700 if item.mode & 0o111 else 0o600)
                inventory[Path(*p.parts[1:]).as_posix()] = digest(b)
    components = sbom["components"]
    expected = {c["name"]:c["hashes"][0]["content"] for c in components}
    if len(expected) != len(components) or inventory != expected:
        raise ValueError("archive SBOM inventory mismatch")
    return target/prefix


def verify_candidate(dist, commit):
    from build_v022_candidate import REQUIRED_POLICY
    expected_files = {CANDIDATE, "manifest.json", "provenance.json", "sbom.cdx.json", "SHA256SUMS"}
    if {p.name for p in dist.iterdir()} != expected_files or any(p.is_symlink() or not p.is_file() for p in dist.iterdir()):
        raise ValueError("candidate inventory mismatch")
    sums = {}
    for line in (dist/"SHA256SUMS").read_text().splitlines():
        h, name = line.split("  ", 1)
        if name in sums or name not in expected_files-{"SHA256SUMS"} or digest((dist/name).read_bytes()) != h:
            raise ValueError("candidate checksum mismatch")
        sums[name] = h
    if set(sums) != expected_files-{"SHA256SUMS"}:
        raise ValueError("candidate checksum inventory")
    m = json.loads((dist/"manifest.json").read_bytes())
    p = json.loads((dist/"provenance.json").read_bytes())
    sbom = json.loads((dist/"sbom.cdx.json").read_bytes())
    tree = subprocess.check_output(["git","-c","safe.directory="+str(ROOT),"-C",str(ROOT),
                                    "rev-parse",commit+"^{tree}"],text=True).strip()
    if (m["schema"] != "hashburst-node-candidate-manifest-v1" or m["release"] != "v0.2.2"
        or m["source_commit"] != commit or m["artifact"] != CANDIDATE
        or m["sha256"] != sums[CANDIDATE] or m["size"] != (dist/CANDIDATE).stat().st_size
        or m["signed"] is not False or m["public_distribution_authorized"] is not False
        or m["automatic_production_apply"] is not False
        or p["schema"] != "hashburst-node-candidate-provenance-v1"
        or p["source_repository"] != "https://github.com/hashburst/node"
        or p["source_commit"] != commit or p["source_tree"] != tree
        or p["artifact_sha256"] != sums[CANDIDATE] or p["sbom_sha256"] != sums["sbom.cdx.json"]
        or p["signed"] is not False or sbom["metadata"]["component"]["version"] != "0.2.2"):
        raise ValueError("candidate provenance mismatch")
    with tarfile.open(dist/CANDIDATE) as t:
        policy = json.load(t.extractfile("HashBurst-Node-v0.2.2/release/production-policy-v0.2.2.json"))
    if any(type(policy.get(k)) is not type(v) or policy[k] != v for k,v in REQUIRED_POLICY.items()):
        raise ValueError("candidate policy mismatch")
    return sbom


def run(cache, dist, installer, commit):
    sys.path.insert(0,str(installer))
    from lib.v221_node_acceptance import (checked_source, isolated, verified_package, extract_enrollment,
        ENROLLMENT, init_identity, tree_snapshot, package_run, verify_installed, status, node_cli,
        journal_rows, require, PATH)
    isolated()
    checked_source(installer, INSTALLER)
    require(subprocess.check_output(["git","-c","safe.directory="+str(ROOT),"-C",str(ROOT),
                                      "rev-parse","HEAD"],text=True).strip() == commit, "candidate source SHA mismatch")
    payload=verified_package(cache)
    require(payload["assets"]["HashBurst-Node-v0.2.1.tar.gz"] == PREDECESSOR_DIGEST, "predecessor digest mismatch")
    sbom=verify_candidate(dist, commit)
    old_umask=os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix="hb-node-v022-acceptance-", dir="/tmp") as d:
            root=Path(d)
            source=extract(cache/"HashBurst-Node-v0.2.1.tar.gz",root/"predecessor","HashBurst-Node-v0.2.1",
                           json.loads((cache/"sbom.cdx.json").read_bytes()))
            candidate=extract(dist/CANDIDATE,root/"candidate","HashBurst-Node-v0.2.2",sbom)
            vendor=extract_enrollment((ROOT/ENROLLMENT).read_bytes(),root/"enroll")
            runtime,state=root/"runtime",root/"state"
            state.mkdir(mode=0o700)
            identities=state/"identities"; identities.mkdir(mode=0o700)
            pw,cpw=secrets.token_hex(32),secrets.token_hex(32)
            ns,np=init_identity(vendor,identities,"node",pw)
            cs,cp=init_identity(vendor,identities,"controller",cpw)
            identity_before=tree_snapshot(identities)
            package_run(source,"install-v0.2.1.sh",runtime,state)
            prior=runtime/"releases/v0.2.1"
            current=runtime/"current"
            require(current.resolve()==prior,"predecessor selection")
            verify_installed(source,prior)
            prior_before=tree_snapshot(prior)
            status(prior,ns,np,vendor,pw)
            journal=state/"control"/"anti-replay.sqlite"
            out=root/"output"; out.mkdir()
            def create(release,name,ttl=300):
                path=out/(name+".json")
                node_cli(release,["intent-create","--state",cs,"--controller-public",cp,
                    "--node-public",np,"--out",path,"--ttl",ttl],password=cpw,label="intent create")
                return path
            def process(release,intent,name,reason,rc):
                path=out/(name+".json")
                node_cli(release,["intent-process","--state",ns,"--node-public",np,
                    "--controller-public",cp,"--intent",intent,"--journal",journal,"--out",path],
                    password=pw,expected_rc=rc,label="intent process")
                v=node_cli(release,["result-verify","--controller-public",cp,"--node-public",np,
                    "--result",path],label="result verify")
                require(v["result"]==("ACK" if rc==0 else "NACK") and v["reason"]==reason
                    and v["intent_sha256"]==digest(intent.read_bytes()) and v["production_apply"] is False
                    and v["network_calls"]==0 and v["miner_configuration_modified"] is False
                    and v["history_or_policy_modified"] is False,"signed result boundary")
            first=create(prior,"prior-intent")
            process(prior,first,"prior-ack","accepted_read_only_probe",0)
            rows=journal_rows(journal)
            require(len(rows)==1,"initial journal missing")
            before=tree_snapshot(state)
            # Default official installer still cannot install an unsigned candidate.
            env={"PATH":PATH,"HB_NODE_STATE":str(state),"PYTHONDONTWRITEBYTECODE":"1"}
            cmd=["sh",str(candidate/"packaging/install-v0.2.2.sh"),str(runtime)]
            def install(mode,rc):
                result=subprocess.run(cmd+mode,cwd=candidate,env=env,stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL,timeout=30)
                require(result.returncode==rc,"candidate install rc="+str(result.returncode))
            install([],1)
            require(current.resolve()==prior and tree_snapshot(state)==before,"denied install modified state")
            install(["--isolated-candidate"],0)
            installed=runtime/"releases/v0.2.2"
            require(current.resolve()==installed and tree_snapshot(state)==before,"upgrade state changed")
            verify_installed(candidate,installed)
            installed_before=tree_snapshot(installed)
            live=status(installed,ns,np,vendor,pw)
            require(live["version"]=="0.2.2" and live["control_plane"]["signed_intents"] is True,
                    "candidate live status mismatch")
            process(installed,first,"upgrade-replay","replay_detected",3)
            second=create(installed,"new-intent")
            process(installed,second,"new-ack","accepted_read_only_probe",0)
            process(installed,create(installed,"expired",-60),"expired-nack","intent_expired_or_not_yet_valid",3)
            wrong=json.loads(second.read_bytes()); wrong["payload"]["production_apply"]=True
            tamper=out/"tampered.json"; tamper.write_text(json.dumps(wrong))
            process(installed,tamper,"tamper-nack","invalid Ed25519 control signature",3)
            after=journal_rows(journal)
            require(len(after)==2 and all(r in after for r in rows),"journal continuity")
            require(tree_snapshot(identities)==identity_before,"identity changed")
            before_rollback=tree_snapshot(state)
            pending=state/"exploration"/"explore-acceptance"; pending.mkdir()
            (pending/"pre-state.json").write_text("{}")
            blocked=tree_snapshot(state)
            package_run(candidate,"rollback-v0.2.2.sh",runtime,state,rc=5)
            require(current.resolve()==installed and tree_snapshot(state)==blocked,"blocked rollback changed state")
            (pending/"pre-state.json").unlink(); pending.rmdir()
            require(tree_snapshot(state)==before_rollback,"fixture cleanup changed state")
            package_run(candidate,"rollback-v0.2.2.sh",runtime,state)
            require(current.resolve()==prior and tree_snapshot(state)==before_rollback,"rollback changed state")
            status(prior,ns,np,vendor,pw)
            process(prior,second,"rollback-replay","replay_detected",3)
            require(tree_snapshot(state)==before_rollback and journal_rows(journal)==after,"rollback replay continuity")
            require(tree_snapshot(prior)==prior_before and tree_snapshot(installed)==installed_before,
                    "release trees changed")
            install(["--isolated-candidate"],4)
            require(current.resolve()==prior and tree_snapshot(state)==before_rollback,"duplicate changed state")
            print("NODE_V022_SIGNED_PREDECESSOR_VERIFIED=PASS")
            print("NODE_V022_CANDIDATE_REAL_UPGRADE_ROLLBACK=PASS")
            print("NODE_V022_IDENTITY_ANTI_REPLAY_PRESERVATION=PASS")
            print("NODE_V022_LIVE_STATUS_CONSISTENCY=PASS")
            print("NODE_V022_AUTOMATIC_PRODUCTION_APPLY_DISABLED=PASS")
            print("NODE_V022_CANDIDATE_RELEASE_SIGNATURE=NOT_AUTHORIZED_NOT_TESTED")
    finally:
        os.umask(old_umask)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--predecessor-cache",type=Path,required=True)
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--installer-source",type=Path,required=True)
    p.add_argument("--commit",required=True)
    a=p.parse_args()
    try:
        run(a.predecessor_cache.resolve(),a.candidate.resolve(),a.installer_source.resolve(),a.commit)
    except Exception as e:
        # Never pass a private PTY transcript to CI logs.
        safe=str(e) if type(e) is ValueError and len(str(e))<150 else type(e).__name__
        print("NODE_V022_ACCEPTANCE_FAILURE="+safe,file=sys.stderr)
        sys.exit(1)
