from pathlib import Path
import subprocess
import sys
ROOT = Path(__file__).resolve().parents[2]
GATE = ROOT / "tools/v020rc1_gate.py"
INIT = ROOT / "src/hashburst_node/__init__.py"
def test_historical_rc1_gate_is_independent_of_current_package_version():
    original = INIT.read_text()
    assert '__version__ = "0.2.0-rc1"' not in original
    result = subprocess.run([sys.executable, str(GATE)], cwd=ROOT, text=True, capture_output=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS: v0.2.0-rc1 static release gate" in result.stdout
    gate_text = GATE.read_text()
    assert 'manifest["release"] == "v0.2.0-rc1"' in gate_text
    assert 'sbom["metadata"]["component"]["version"] == "0.2.0-rc1"' in gate_text
