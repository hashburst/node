"""A disposable fixture exercises signable format; no official signing key."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools"))
import build_v022_final as builder
import verify_v022_signature as verifier


class FinalBuilder(unittest.TestCase):
    def test_candidate_cannot_build_final(self):
        with tempfile.TemporaryDirectory() as d:
            commit=subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip()
            out=Path(d)/"final"
            p=subprocess.run([sys.executable,str(ROOT/"tools/build_v022_final.py"),"--commit",commit,"--out",str(out)],
                             cwd=ROOT,capture_output=True,text=True)
            self.assertNotEqual(p.returncode,0)
            self.assertIn("release policy rejected",p.stderr)
            self.assertFalse(out.exists())

    def test_bound_fixture_reproducibility_signature_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); repo=root/"repo"; repo.mkdir()
            def git(*args):
                return subprocess.check_output(["git","-C",str(repo),*args])
            git("init","-q")
            git("config","user.email","fixture@example.invalid")
            git("config","user.name","Fixture")
            for name in builder.PATHS:
                p=repo/name
                if name in ("src","config","schemas"):
                    p.mkdir(parents=True)
                    (p/"fixture").write_text(name)
                else:
                    p.parent.mkdir(parents=True,exist_ok=True)
                    p.write_text("fixture")
            (repo/"src/hashburst_node").mkdir()
            (repo/"src/hashburst_node/__init__.py").write_text('__version__ = "0.2.2"\n')
            policy=repo/builder.POLICY
            policy.write_text(json.dumps(builder.REQUIRED_POLICY))
            git("add","."); git("commit","-qm","fixture candidate")
            prior=git("rev-parse","HEAD").decode().strip()
            approval=dict(builder.REQUIRED,acceptance_evidence={"candidate_source_commit":prior,
                     "candidate_workflow_run":1,"distribution_approval":"TEST FIXTURE ONLY"})
            policy.write_text(json.dumps(approval))
            git("add","."); git("commit","-qm","fixture accepted")
            commit=git("rev-parse","HEAD").decode().strip()
            with patch.object(builder,"git",git):
                builder.build(commit,root/"a")
                builder.build(commit,root/"b")
                out=root/"a"
                self.assertEqual({p.name:p.read_bytes() for p in out.iterdir()},
                                 {p.name:p.read_bytes() for p in (root/"b").iterdir()})
                self.assertFalse((out/"release-payload.sig").exists())
                key=Ed25519PrivateKey.generate()
                pub=key.public_key()
                der=pub.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
                (out/"hashburst-release-ed25519-public.pem").write_bytes(pub.public_bytes(
                    serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
                (out/"release-payload.sig").write_bytes(key.sign((out/"release-payload.json").read_bytes()))
                with self.assertRaises(ValueError):
                    verifier.verify(out,commit)
                with patch.object(verifier,"PIN",hashlib.sha256(der).hexdigest()):
                    self.assertEqual(verifier.verify(out,commit)["source_commit"],commit)
                    (out/"manifest.json").write_text("{}")
                    with self.assertRaises(ValueError):
                        verifier.verify(out,commit)
                (repo/"hb_node.py").write_text("unreviewed executable")
                git("add","."); git("commit","-qm","unreviewed mutation")
                with self.assertRaisesRegex(ValueError,"differs from accepted candidate"):
                    builder.build(git("rev-parse","HEAD").decode().strip(),root/"bad")
                self.assertFalse((root/"bad").exists())


if __name__=="__main__":
    unittest.main()
