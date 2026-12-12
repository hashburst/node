from pathlib import Path
from hashburst_node.cpuminer_bash_argv_config import CpuminerBashArgvConfig
LIVE = (
    b"#!/bin/bash\n"
    b"cd /opt/cpuminer-opt-3.18.0\n"
    b"\n"
    b"./cpuminer -a yescrypt \\\n"
    b"-o stratum+tcp://redacted.invalid:1 \\\n"
    b"-u REDACTED_WORKER \\\n"
    b"-p REDACTED=PASSWORD\n"
)
def test_live_153_literal_shape_capture_apply_restore(tmp_path: Path):
    p=tmp_path/"start.sh"; p.write_bytes(LIVE); p.chmod(0o700)
    c=CpuminerBashArgvConfig(expected_launcher=str(p))
    b={"launcher":str(p),"algorithm":"yescrypt"}
    pre=c.capture(b)
    assert pre["tuning"] == {"threads":None,"cpu_priority":None}
    assert "REDACTED" not in repr(pre)
    c.apply(b,{"threads":1})
    after=p.read_bytes()
    assert after != LIVE
    assert b"\n-o stratum+tcp://redacted.invalid:1 \\\n" in after
    assert b"\n-u REDACTED_WORKER \\\n" in after
    assert b"\n-p REDACTED=PASSWORD -t 1\n" in after
    c.restore(b,pre)
    assert p.read_bytes()==LIVE
