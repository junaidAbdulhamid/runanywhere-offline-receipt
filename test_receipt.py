from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
CLI = HERE / "receipt.py"
DATA = json.loads((HERE / "demo.json").read_text(encoding="utf-8"))


class ReceiptCLI(unittest.TestCase):
    def run_cli(self, path):
        return subprocess.run([sys.executable, str(CLI), str(path)], capture_output=True, check=False)

    def payload(self, payload, expected_status):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            path.write_bytes(payload)
            run = self.run_cli(path)
        self.assertEqual(run.returncode, expected_status, run)
        if expected_status == 2:
            self.assertEqual(run.stdout, b"")
            self.assertIn(b"Invalid receipt:", run.stderr)
            return None
        self.assertEqual(run.stderr, b"")
        return json.loads(run.stdout)

    def single(self, run, code=1):
        return self.payload(json.dumps({"schema": DATA["schema"], "runs": [run]}).encode(), code)["runs"][0]

    def start(self):
        return deepcopy(DATA["runs"][0])

    def test_demo_exact_bytes_and_exit(self):
        run = self.run_cli(HERE / "demo.json")
        self.assertEqual(run.returncode, 1)
        self.assertEqual(run.stdout, (HERE / "expected.json").read_bytes())
        self.assertEqual(run.stderr, b"")

    def test_usable_local_clean_exit(self):
        self.assertEqual(self.single(self.start(), 0)["result"], "EVIDENCED")

    def test_missing_cache_not_connection_required(self):
        run = self.start()
        run["cached_model_before_demo"] = None
        self.assertEqual(self.single(run)["reasons"], ["cached_model_unreported"])

    def test_wrong_cached_model(self):
        run = self.start()
        run["cached_model_before_demo"] = "wrong"
        self.assertIn("cached_model_mismatch", self.single(run)["reasons"])

    def test_wrong_engine_model(self):
        run = self.start()
        run["steps"][1]["model"] = "wrong"
        self.assertIn("step_model_mismatch:generate", self.single(run)["reasons"])

    def test_unknown_extension_requires_review(self):
        run = self.start()
        run["steps"].append({"stage": "extension", "location": "unreported", "model": None})
        self.assertIn("location_unreported:extension", self.single(run)["reasons"])

    def test_declared_connection_takes_precedence(self):
        run = deepcopy(DATA["runs"][1])
        run["cached_model_before_demo"] = None
        self.assertEqual(self.single(run)["result"], "REQUIRES_CONNECTION")

    def test_missing_generate_and_empty_are_separate(self):
        self.assertEqual(self.single(DATA["runs"][2])["reasons"], ["missing_step:generate"])
        self.assertEqual(self.single(DATA["runs"][3])["reasons"], ["response:empty"])

    def test_bad_order_requires_review(self):
        run = self.start()
        run["steps"].reverse()
        self.assertIn("required_steps_out_of_order", self.single(run)["reasons"])

    def test_online_mode_not_offline_evidence(self):
        run = self.start()
        run["session"] = "online"
        self.assertIn("session:online", self.single(run)["reasons"])

    def test_duplicate_stage_refused(self):
        run = self.start()
        run["steps"].append(deepcopy(run["steps"][0]))
        self.payload(json.dumps({"schema": DATA["schema"], "runs": [run]}).encode(), 2)

    def test_duplicate_run_refused(self):
        self.payload(json.dumps({"schema": DATA["schema"], "runs": [self.start(), self.start()]}).encode(), 2)

    def test_empty_and_extra_and_duplicate_key_refused(self):
        for value in [
            {"schema": DATA["schema"], "runs": []},
            {"schema": DATA["schema"], "runs": [self.start()], "extra": 42},
        ]:
            self.payload(json.dumps(value).encode(), 2)
        self.payload(b'{"schema":"offline-demo-receipt/v1","runs":[],"runs":[]}', 2)

    def test_rejects_nonfinite_and_invalid_utf8(self):
        self.payload(b'{"schema":NaN,"runs":[]}', 2)
        self.payload(b'\xff', 2)


if __name__ == "__main__":
    unittest.main()
