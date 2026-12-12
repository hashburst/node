import pathlib
import hashburst_node.permanent_apply as pa

def runtime_source():
    return pathlib.Path(pa.__file__).read_text()

def test_cpuminer_adapter_is_permanent_apply_allowlisted():
    s=runtime_source()
    assert "cpuminer-systemd-v1" in s
    allowed=getattr(pa,"PERMANENT_APPLY_ALLOWED_ADAPTERS",None)
    assert allowed is not None
    assert "cpuminer-systemd-v1" in allowed

def test_allowlist_preserves_existing_adapters():
    allowed=pa.PERMANENT_APPLY_ALLOWED_ADAPTERS
    assert "rainbowminer-json-v1" in allowed
    assert "rainbowminer-command-v1" in allowed

def test_allowlist_exact():
    assert pa.PERMANENT_APPLY_ALLOWED_ADAPTERS == frozenset({
        "rainbowminer-json-v1",
        "rainbowminer-command-v1",
        "cpuminer-systemd-v1",
    })
