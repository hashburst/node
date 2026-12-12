from pathlib import Path
import importlib

def _fixture(tmp_path: Path):
    # Synthetic shape derived only from redacted .153 discovery:
    # bash shebang, seven lines, multiline backslash command, yescrypt,
    # pool/worker/password present, tuning flags absent.
    p=tmp_path/"start.sh"
    p.write_text(
        "#!/bin/bash\n"
        "cd /opt/cpuminer-opt-3.18.0\n"
        "\n"
        "./cpuminer -a yescrypt \\\n"
        "  -o stratum+tcp://redacted.invalid:1 \\\n"
        "  -u REDACTED_WORKER \\\n"
        "  -p=REDACTED_PASSWORD\n",
        encoding="utf-8",
    )
    p.chmod(0o700)
    return p

def _module():
    # RED requirement: rc3 must provide a dedicated bounded editor for the
    # real multiline Bash launcher. rc2 intentionally has no such module.
    return importlib.import_module("hashburst_node.cpuminer_bash_argv_config")

def test_rc3a_accepts_only_observed_multiline_bash_shape(tmp_path):
    m=_module()
    p=_fixture(tmp_path)
    editor=m.CpuminerBashArgvConfig(expected_launcher=str(p))
    state=editor.capture({"launcher":str(p),"algorithm":"yescrypt"})
    assert state["algorithm"]=="yescrypt"
    assert state["tuning"]["threads"] is None
    assert "pool" not in repr(state).lower()
    assert "password" not in repr(state).lower()

def test_rc3a_can_introduce_only_threads_and_restore_byte_exact(tmp_path):
    m=_module()
    p=_fixture(tmp_path); before=p.read_bytes()
    editor=m.CpuminerBashArgvConfig(expected_launcher=str(p))
    binding={"launcher":str(p),"algorithm":"yescrypt"}
    pre=editor.capture(binding)
    editor.apply(binding,{"threads":1})
    after=p.read_bytes()
    assert after != before
    assert b" -t 1" in after
    editor.restore(binding,pre)
    assert p.read_bytes()==before

def test_rc3a_rejects_identity_and_shell_surface_changes(tmp_path):
    m=_module()
    p=_fixture(tmp_path)
    editor=m.CpuminerBashArgvConfig(expected_launcher=str(p))
    binding={"launcher":str(p),"algorithm":"yescrypt"}
    for change in (
        {"algorithm":"sha256d"},{"pool":"x"},{"worker":"x"},{"password":"x"},
        {"binary":"/tmp/x"},{"command":"id"},{"url":"https://x.invalid"},
        {"unit":"other.service"},
    ):
        try:
            editor.apply(binding,change)
        except Exception:
            pass
        else:
            raise AssertionError("unsafe change accepted: "+next(iter(change)))
