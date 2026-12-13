import sqlite3
import hashlib
from hashburst_node.mining_adapter import telemetry_snapshot

def test_checkpointed_wal(tmp_path):
    (tmp_path / "accelerator.py").write_text("# fixture")
    (tmp_path / "policy.json").write_text("{}")
    path = tmp_path / "history.sqlite"
    db = sqlite3.connect(path)
    assert db.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
    db.execute("CREATE TABLE samples(worker TEXT,sampled INTEGER,profile TEXT,payload TEXT)")
    db.execute("CREATE TABLE collections(collected INTEGER,payload TEXT)")
    db.execute("INSERT INTO samples VALUES ('worker',1,'profile','{}')")
    db.commit()
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.close()
    assert not (tmp_path / "history.sqlite-wal").exists()
    assert path.read_bytes()[18:20] == bytes([2,2])
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    result = telemetry_snapshot(tmp_path)
    assert result["samples_total"] == 1
    assert result["history_read_mode"] == "wal-checkpointed"
    assert result["read_only"] is True
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
