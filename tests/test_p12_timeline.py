import json
import os
import tempfile
import unittest
from pathlib import Path

from gaming_doctor.timeline import (
    _appid_seen,
    _ppid,
    aggregate,
    classify_process,
    diff,
    snapshot_processes,
)

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bin" / "gaming-doctor"


class TimelineUnitTests(unittest.TestCase):
    def test_ppid_parser(self):
        self.assertEqual(100, _ppid("123 (game process) S 100 1 1 0 0"))

    def test_appid_boundary(self):
        self.assertTrue(_appid_seen("steam -applaunch 381210", "381210"))
        self.assertFalse(_appid_seen("steam -applaunch 13812100", "381210"))

    def test_classification(self):
        self.assertEqual("steam_client", classify_process("steam", "steam"))
        self.assertEqual("proton_runtime", classify_process("python", "Proton waitforexitandrun"))
        self.assertEqual("wine_runtime", classify_process("wineserver", "wineserver"))
        self.assertEqual("gamescope", classify_process("gamescope", "gamescope"))
        self.assertEqual("game_candidate", classify_process("Game.exe", "", True))
        self.assertIsNone(classify_process("bash", "bash", False))

    def test_aggregate_and_diff(self):
        rows = {
            1: {"appid_marker": False, "category": "steam_client"},
            2: {"appid_marker": True, "category": "proton_runtime"},
        }
        current = aggregate(rows, {2})
        self.assertEqual(2, current["relevant_process_count"])
        self.assertEqual(1, current["appid_marker_count"])
        self.assertTrue(any(x["type"] == "category_observed" for x in diff(None, current, 0)))

    def test_target_lineage_fixture(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            def make_proc(pid, ppid, comm, argv):
                p = root / str(pid)
                p.mkdir()
                (p / "stat").write_text(f"{pid} ({comm}) S {ppid} 0 0 0 0\n")
                (p / "comm").write_text(comm + "\n")
                (p / "cmdline").write_bytes(b"\0".join(x.encode() for x in argv) + b"\0")

            make_proc(100, 1, "steam", ["steam", "-applaunch", "381210"])
            make_proc(101, 100, "proton", ["python", "proton"])
            make_proc(102, 101, "game.exe", ["game.exe"])

            rows, targets = snapshot_processes(root, "381210", None, set())
            self.assertEqual({100, 101, 102}, targets)
            self.assertEqual("proton_runtime", rows[101]["category"])
            self.assertEqual("game_candidate", rows[102]["category"])


class P12ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import subprocess
        p = subprocess.run(
            [str(BIN), "session", "--duration", "0", "--json"],
            capture_output=True, text=True, check=True, timeout=50,
        )
        cls.raw = p.stdout
        cls.data = json.loads(p.stdout)

    def test_header(self):
        self.assertEqual(1, self.data["schema_version"])
        self.assertEqual("P12", self.data["phase"])
        self.assertIs(self.data["read_only"], True)

    def test_counts(self):
        c = self.data["capture"]
        self.assertEqual(c["sample_count"], len(c["samples"]))
        self.assertEqual(c["event_count"], len(c["events"]))
        self.assertGreaterEqual(c["sample_count"], 1)
        self.assertEqual(self.data["finding_count"], len(self.data["findings"]))

    def test_policy(self):
        p = self.data["policy"]
        self.assertFalse(p["timeline_is_diagnosis"])
        self.assertFalse(p["process_presence_proves_game_health"])
        self.assertFalse(p["single_sample_proves_bottleneck"])
        self.assertTrue(p["runtime_evidence_can_confirm_preconditions_later"])

    def test_privacy(self):
        home = os.environ.get("HOME", "")
        if home and home != "/":
            self.assertNotIn(home, self.raw)
        p = self.data["privacy"]
        for key in (
            "absolute_paths_emitted", "process_names_emitted",
            "raw_process_command_lines_emitted", "process_ids_emitted",
            "environment_values_collected", "account_identifiers_collected",
            "network_identifiers_collected", "tokens_collected",
        ):
            self.assertFalse(p[key])


if __name__ == "__main__":
    unittest.main()
