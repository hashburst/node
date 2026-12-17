"""Status contract for the installed package and signed read-only control."""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from hashburst_node import __version__
from hashburst_node.cli import main
from hashburst_node.control.crypto import sign_envelope
from hashburst_node.control.protocol import make_intent, process_intent, verify_result


def identity(root, role):
    state = root / (role + "-state")
    state.mkdir()
    key = Ed25519PrivateKey.generate()
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    kid = hashlib.sha256(raw).hexdigest()
    public = root / (role + "-public.json")
    public.write_text(json.dumps({"algorithm": "Ed25519", "kind": "public",
        "key_id": kid, "payload": {"role": role, "public_key": raw.hex()}}))
    (state / "private-key.pem").write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(b"disposable-test-only")))
    return state, public, key, kid


def status_cli(state, public):
    out, err = io.StringIO(), io.StringIO()
    args = ["hb-node", "status", "--state-path", str(state), "--node-public", str(public)]
    with patch.object(sys, "argv", args), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main()
    return rc, out.getvalue(), err.getvalue()


def snapshot(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


class RuntimeStatusContract(unittest.TestCase):
    def test_cli_reports_package_capability_without_claiming_enrollment(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            state, public, _, kid = identity(root, "node")
            before = snapshot(root)
            rc, stdout, stderr = status_cli(state, public)
            self.assertEqual((rc, stderr), (0, ""))
            status = json.loads(stdout)
            self.assertEqual(status["version"], __version__)
            self.assertEqual(status["schema"], "hb-node-runtime-status-v1")
            self.assertEqual(status["node_id"], kid)
            self.assertEqual(status["control_plane"], {"signed_intents": True, "production_apply": False})
            self.assertFalse(status["identity"]["enrollment_confirmed"])
            self.assertIsNone(status["identity"]["persistent"])
            self.assertIsNone(status["identity"]["encrypted"])
            self.assertEqual(status["safety"], {"network_calls": 0, "miner_configuration_modified": False,
                                               "history_or_policy_modified": False})
            self.assertEqual(snapshot(root), before)

    def test_missing_state_and_wrong_role_are_rejected_without_writes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            state, public, _, _ = identity(root, "node")
            _, controller, _, _ = identity(root, "controller")
            before = snapshot(root)
            for path, doc in ((root / "missing", public), (state, controller)):
                rc, stdout, stderr = status_cli(path, doc)
                self.assertEqual(rc, 2)
                self.assertEqual(stdout, "")
                self.assertIn("HB_NODE_ERROR:", stderr)
            self.assertFalse((root / "missing").exists())
            self.assertEqual(snapshot(root), before)

    def test_advertised_signed_control_is_read_only_even_for_valid_signed_apply(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ns, np, _, _ = identity(root, "node")
            cs, cp, ck, cid = identity(root, "controller")
            rc, stdout, _ = status_cli(ns, np)
            self.assertEqual(rc, 0)
            self.assertTrue(json.loads(stdout)["control_plane"]["signed_intents"])
            before = (snapshot(ns), snapshot(cs))
            intent, journal, ack, denied, nack = [root / name for name in
                ("intent.json", "journal.sqlite", "ack.json", "denied.json", "nack.json")]
            with patch("getpass.getpass", return_value="disposable-test-only"):
                env = make_intent(cs, cp, np, intent, ttl=60)
                process_intent(ns, np, cp, intent, journal, ack)
                result = verify_result(cp, np, ack)
                self.assertEqual(result["result"], "ACK")
                self.assertIs(result["production_apply"], False)
                payload = dict(env["payload"], production_apply=True, intent_id="forbidden-apply")
                denied.write_text(json.dumps(sign_envelope("intent", "hb-control-intent-v1", cid, ck, payload)))
                process_intent(ns, np, cp, denied, journal, nack)
                result = verify_result(cp, np, nack)
                self.assertEqual(result["result"], "NACK")
                self.assertEqual(result["reason"], "production_apply_denied")
                self.assertIs(result["production_apply"], False)
                self.assertEqual(result["network_calls"], 0)
            self.assertEqual((snapshot(ns), snapshot(cs)), before)
