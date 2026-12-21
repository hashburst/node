"""Actual committed candidate inventory, CLI and fail-closed policy."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools"))
import build_v022_candidate as candidate


def digest(b):
    return hashlib.sha256(b).hexdigest()


class V022Candidate(unittest.TestCase):
    def test_committed_candidate_reproducibility_inventory_and_real_cli(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            sha=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
            for name in ("a","b"):
                subprocess.run([sys.executable,str(ROOT/"tools/build_v022_candidate.py"),
                                "--commit",sha,"--out",str(root/name)],cwd=ROOT,check=True)
            out=root/"a"
            self.assertEqual({p.name:p.read_bytes() for p in out.iterdir()},
                             {p.name:p.read_bytes() for p in (root/"b").iterdir()})
            checksums={name:expected for expected,name in
                       (line.split("  ",1) for line in (out/"SHA256SUMS").read_text().splitlines())}
            self.assertEqual(set(checksums),{p.name for p in out.iterdir()}-{"SHA256SUMS"})
            for name,expected in checksums.items():
                self.assertEqual(digest((out/name).read_bytes()),expected)
            self.assertEqual(set(checksums),{candidate.NAME,"manifest.json","sbom.cdx.json","provenance.json"})
            manifest=json.loads((out/"manifest.json").read_bytes())
            self.assertEqual((manifest["release"],manifest["source_commit"]),("v0.2.2",sha))
            self.assertIs(manifest["signed"],False)
            self.assertIs(manifest["public_distribution_authorized"],False)
            self.assertIs(manifest["automatic_production_apply"],False)
            self.assertEqual(manifest["sha256"],checksums[candidate.NAME])
            sbom=json.loads((out/"sbom.cdx.json").read_bytes())
            provenance=json.loads((out/"provenance.json").read_bytes())
            self.assertEqual(provenance["source_commit"],sha)
            self.assertEqual(provenance["artifact_sha256"],checksums[candidate.NAME])
            self.assertEqual(provenance["sbom_sha256"],checksums["sbom.cdx.json"])
            prefix="HashBurst-Node-v0.2.2/"
            with tarfile.open(out/candidate.NAME) as tar:
                inventory={}
                for item in tar.getmembers():
                    self.assertTrue(item.name==prefix[:-1] or item.name.startswith(prefix))
                    self.assertTrue(item.isdir() or item.isfile())
                    if item.isfile():
                        rel=item.name.removeprefix(prefix)
                        self.assertNotIn(rel,inventory)
                        inventory[rel]=digest(tar.extractfile(item).read())
                expected={c["name"]:c["hashes"][0]["content"] for c in sbom["components"]}
                self.assertEqual(inventory,expected)
                self.assertNotIn("packaging/install-v0.2.1.sh",inventory)
                self.assertNotIn("release/production-policy-v0.2.1.json",inventory)
                tar.extractall(root/"extracted",filter="data")
            release=root/"extracted"/prefix
            state=root/"identity"
            state.mkdir()
            key=Ed25519PrivateKey.generate()
            raw=key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
            public=root/"public.json"
            kid=digest(raw)
            public.write_text(json.dumps({"algorithm":"Ed25519","kind":"public","key_id":kid,
                                          "payload":{"role":"node","public_key":raw.hex()}}))
            env={"PATH":os.environ["PATH"],"PYTHONPATH":str(release/"src"),"PYTHONDONTWRITEBYTECODE":"1"}
            status=json.loads(subprocess.check_output([sys.executable,"-B",str(release/"hb_node.py"),
                "status","--state-path",str(state),"--node-public",str(public)],env=env,cwd=release))
            self.assertEqual(status["version"],"0.2.2")
            self.assertEqual(status["node_id"],kid)
            self.assertEqual(status["control_plane"],{"signed_intents":True,"production_apply":False})
            self.assertIs(status["identity"]["enrollment_confirmed"],False)
            self.assertEqual(list(state.iterdir()),[])
            runtime, persistent=root/"runtime",root/"persistent"
            env["HB_NODE_STATE"]=str(persistent)
            result=subprocess.run(["sh","packaging/install-v0.2.2.sh",str(runtime)],cwd=release,
                                  env=env,capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            if os.getuid()==0:
                self.assertIn("policy rejected: release_status",result.stderr)
            self.assertFalse(runtime.exists())
            self.assertFalse(persistent.exists())
            # Explicit candidate mode cannot authorize arbitrary workspace paths,
            # even on root loopback CI. No selection or state may be created.
            result=subprocess.run(["sh","packaging/install-v0.2.2.sh",str(runtime),"--isolated-candidate"],
                                  cwd=release,env=env,capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            if os.getuid()==0:
                self.assertIn("isolated candidate boundary rejected",result.stderr)
            self.assertFalse(runtime.exists())
            self.assertFalse(persistent.exists())

    def test_policy_rejects_production_apply_before_output(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            repo=root/"repo"
            repo.mkdir()
            subprocess.run(["git","init","-q",str(repo)],check=True)
            policy=repo/candidate.POLICY
            policy.parent.mkdir()
            unsafe=dict(candidate.REQUIRED_POLICY, automatic_production_apply=True)
            policy.write_text(json.dumps(unsafe))
            subprocess.run(["git","-C",str(repo),"add","."],check=True)
            subprocess.run(["git","-C",str(repo),"-c","user.name=fixture","-c","user.email=fixture@example.invalid",
                            "commit","-qm","unsafe fixture"],check=True)
            sha=subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip()
            result=subprocess.run([sys.executable,str(ROOT/"tools/build_v022_candidate.py"),
                                  "--commit",sha,"--out",str(root/"bad")],cwd=repo,capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn("candidate policy rejected: automatic_production_apply",result.stderr)
            self.assertFalse((root/"bad").exists())


if __name__=="__main__":
    unittest.main()
