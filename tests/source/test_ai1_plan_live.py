import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from hashburst_node import planning


class LivePlan(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.db = sqlite3.connect(self.root / "history.sqlite")
        self.addCleanup(self.db.close)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA wal_autocheckpoint=0")
        self.db.execute("CREATE TABLE worker_health (collected INT, healthy INT)")
        self.db.execute("INSERT INTO worker_health VALUES (?,1)", (int(time.time()),))
        self.db.commit()
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()

    def test_committed_health_change(self):
        self.db.execute("UPDATE worker_health SET healthy=0")
        self.db.commit()
        result = planning._health(self.root, int(time.time()), 60)
        self.assertEqual(result["unhealthy"], 1)
        self.assertEqual(result["healthy_fresh"], 0)

    def test_reported_version_and_hold(self):
        key = Ed25519PrivateKey.generate()
        (self.root / "policy.json").write_text(json.dumps({"max_temperature_c": 80}))
        baseline = {k:"a"*64 for k in ("accelerator.py","policy.json","history.sqlite")}
        snap = dict(newest_sample_at=int(time.time()), temperature_c_max=55, schema="snapshot", source="fixture")
        policy = dict(max_age_seconds=60, economics_usable=True, price_state="fresh", price_observed_at=int(time.time()))
        (self.root / "market.json").write_text("{}")
        for version in ("0.1.2", "0.1.4"):
            if version == "0.1.4":
                policy.update(market_state=policy.pop("price_state"),
                              market_observed_at=policy.pop("price_observed_at"))
            for action in ("hold", "recommend_profile"):
                shadow = dict(proposal_sha256="b"*64, decision_counts={action:1}, decisions_total=1)
                with patch.multiple(planning, baseline=lambda root:(root, baseline),
                                    status=lambda root:dict(version=version, policy=policy),
                                    telemetry_snapshot=lambda root:snap, shadow=lambda *args:shadow,
                                    unchanged=lambda *args:None):
                    result = planning.build_signed_proposal(self.root, self.root, "test-node", key)
                proposal = planning.verify_proposal(key.public_key(), "test-node", Path(result["proposal_file"]))
                self.assertEqual(proposal["provenance"]["accelerator_version"], version)
                self.assertEqual(proposal["decision"] == "blocked", action == "hold")
                self.assertFalse(proposal["production_apply"])
                self.assertFalse(proposal["apply_supported"])
