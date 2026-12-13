import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import time
import pytest
from hashburst_node import mining_adapter as bridge

def test_real_ai1(tmp_path):
    source = os.environ.get("HB_REAL_AI1_ROOT")
    if not source:
        pytest.skip("real AI1 checkout not supplied")
    source = Path(source)
    shutil.copyfile(source / "accelerator.py", tmp_path / "accelerator.py")
    shutil.copyfile(source / "policy.example.json", tmp_path / "policy.json")
    spec = importlib.util.spec_from_file_location("real_ai1", tmp_path / "accelerator.py")
    ai = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ai)
    now = int(time.time())
    db = ai.database(tmp_path / "history.sqlite")
    db.execute("INSERT INTO samples VALUES (?,?,?,?)", ("fixture",now,"fixture",json.dumps({"worker":"fixture","profile":"fixture","sampled":now,"watts":100,"accepted":1})))
    db.commit()
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.close()
    market = {"schema":"hashburst-market-observation-v1","observed_at":now,"expires_at":now+json.loads((tmp_path / "policy.json").read_text())["market_max_age_seconds"],
              "fiat_currency":"EUR","btc_fiat":70050,
              "sources":[{"provider":"coingecko","btc_fiat":70000,"observed_at":now,"response_sha256":"a"*64},
                         {"provider":"coinbase","btc_fiat":70100,"observed_at":now,"response_sha256":"b"*64}],
              "cross_check":{"sources_usable":2,"max_deviation_ratio":50/70050,"accepted":True},"production_apply":False}
    (tmp_path / "market.json").write_text(json.dumps(market))
    names = ("accelerator.py","policy.json","history.sqlite","market.json")
    before = {n:hashlib.sha256((tmp_path/n).read_bytes()).hexdigest() for n in names}
    assert bridge.capabilities(tmp_path)["accelerator_version"] == "0.1.4"
    assert bridge.telemetry_snapshot(tmp_path)["samples_total"] == 1
    assert bridge.status(tmp_path)["apply_supported"] is False
    assert bridge.shadow(tmp_path,tmp_path/"proposals")["apply_supported"] is False
    assert before == {n:hashlib.sha256((tmp_path/n).read_bytes()).hexdigest() for n in names}
