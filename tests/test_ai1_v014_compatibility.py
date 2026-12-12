import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from hashburst_node import mining_adapter as adapter


class AI1Compatibility(unittest.TestCase):
    def test_status_versions(self):
        for version in ("0.1.2", "0.1.4"):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for name in adapter.CRITICAL + ("market.json",):
                    (root / name).write_text("{}")
                doctor = dict(version=version, accelerator_mode="shadow", apply_supported=False)
                status = dict(version=version, mode="shadow", read_only=True, apply_supported=False)
                with patch.object(adapter, "run_json", side_effect=[doctor, status]) as run:
                    self.assertEqual(adapter.status(root), status)
                    args = run.call_args.args[1]
                    self.assertEqual("--market" in args, version == "0.1.4")

    def test_missing_market_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in adapter.CRITICAL:
                (root / name).write_text("{}")
            with patch.object(adapter, "run_json", return_value=dict(version="0.1.4", accelerator_mode="shadow", apply_supported=False)):
                with self.assertRaisesRegex(adapter.MiningError, "market_observation_missing"):
                    adapter.status(root)

    def test_apply_and_unknown_version_refused(self):
        for version, apply in (("0.1.4", True), ("0.1.5", False)):
            with patch.object(adapter, "run_json", return_value=dict(version=version, accelerator_mode="shadow", apply_supported=apply)):
                with self.assertRaises(adapter.MiningError):
                    adapter.accelerator_version(Path("."))

if __name__ == "__main__":
    unittest.main()
