import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from hashburst_node import mining_adapter as adapter

class LiveWal(unittest.TestCase):
    def test_committed_uncheckpointed_samples(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("accelerator.py", "policy.json"):
                (root / name).write_text("{}")
            path = root / "history.sqlite"
            with sqlite3.connect(path) as writer:
                writer.execute("PRAGMA journal_mode=WAL")
                writer.execute("PRAGMA wal_autocheckpoint=0")
                writer.execute("CREATE TABLE samples(worker TEXT,sampled INTEGER,profile TEXT,payload TEXT)")
                writer.execute("CREATE TABLE collections(collected INTEGER,payload TEXT)")
                writer.commit()
                writer.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                for worker, stamp, watts in [("a",1,10),("a",2,20),("b",2,30)]:
                    writer.execute("INSERT INTO samples VALUES(?,?,?,?)",(worker,stamp,"fixture",json.dumps({"watts":watts,"accepted":2})))
                writer.execute("INSERT INTO collections VALUES(?,?)",(2,json.dumps({"workers":2})))
                writer.commit()
                writer.execute("INSERT INTO samples VALUES(?,?,?,?)",("uncommitted",3,"fixture","{}"))
                before = {p: adapter.sha(p) for p in (path,Path(str(path)+"-wal"))}
                with patch.object(adapter,"run_json",side_effect=AssertionError("offline only")):
                    result = adapter.telemetry_snapshot(root)
                self.assertEqual(result["samples_total"],3)
                self.assertEqual(result["workers_total"],2)
                self.assertEqual(result["power_w_total_latest"],50)
                self.assertEqual(result["accepted_total_latest"],4)
                self.assertEqual(result["history_read_mode"],"wal-snapshot")
                self.assertEqual(result["source"],"accelerator-history-0.1.2")
                self.assertEqual(before,{p:adapter.sha(p) for p in before})
                writer.rollback()
            writer.close()
