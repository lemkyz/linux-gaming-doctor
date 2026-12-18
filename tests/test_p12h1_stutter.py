import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from gaming_doctor.stutter import (
    StutterLogError, diagnose_stutter, percentile, read_mangohud_csv,
)
from gaming_doctor.timeline import _appid_seen


ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bin" / "gaming-doctor"


def make_log(root: Path, frametimes: list[float], stride: int = 1,
             metadata: bool = True, elapsed: bool = True, extras: str = "") -> Path:
    path = root / "PRIVATE_NAME_token_123.csv"
    rows = []
    if metadata:
        rows += ["os,cpu,gpu,ram,kernel,driver,cpuscheduler",
                 "SecretOS,PRIVATE_NAME,PRIVATE_GPU,PRIVATE_ID,SECRET_HOST,SENSITIVE,yes"]
    header = "fps,frametime,cpu_load,gpu_load,gpu_temp,gpu_core_clock"
    if elapsed:
        header += ",elapsed"
    if extras:
        header += "," + extras
    rows.append(header)
    t = 0.0
    for i, ms in enumerate(frametimes):
        t += ms * stride
        line = f"{1000/ms:.6f},{ms:.6f},{40+i%8},{20+i%18},65,1500"
        if elapsed:
            line += f",{int(t*1_000_000)}"
        if extras:
            line += ",IGNORE_ME"
        rows.append(line)
    path.write_text("\n".join(rows) + "\n")
    return path


class P12H1StutterTests(unittest.TestCase):
    def test_mangohud_preamble_ignored_and_no_path_leak(self):
        with tempfile.TemporaryDirectory() as td:
            path = make_log(Path(td), [16.667] * 120)
            report = diagnose_stutter(path)
            raw = json.dumps(report)
            self.assertNotIn("PRIVATE_NAME", raw)
            self.assertNotIn("SECRET_HOST", raw)
            self.assertNotIn(td, raw)
            self.assertEqual(2, report["source"]["metadata_lines_ignored"])
            self.assertEqual("per_frame_likely", report["frame_pacing"]["sampling_quality"])
            self.assertTrue(report["frame_pacing"]["low_fps_statistics_valid"])
            self.assertEqual(0, report["frame_pacing"]["spike_sample_count"])

    def test_microstutter_spikes_and_bursts(self):
        with tempfile.TemporaryDirectory() as td:
            samples = [8.33] * 120
            samples[30] = 48.0
            samples[31] = 60.0
            samples[80] = 72.0
            report = diagnose_stutter(make_log(Path(td), samples))
            p = report["frame_pacing"]
            self.assertEqual(3, p["spike_sample_count"])
            self.assertEqual(2, p["burst_count"])
            self.assertGreater(p["p99_ms"], 40)
            self.assertLess(p["one_percent_low_fps"], 30)
            self.assertEqual("UNKNOWN", report["findings"][0]["root_cause"])

    def test_sparse_log_lows_unavailable(self):
        with tempfile.TemporaryDirectory() as td:
            report = diagnose_stutter(make_log(Path(td), [16.66] * 140, stride=5))
            self.assertEqual("sampled", report["frame_pacing"]["sampling_quality"])
            self.assertIsNone(report["frame_pacing"]["one_percent_low_fps"])
            self.assertFalse(report["frame_pacing"]["low_fps_statistics_valid"])

    def test_missing_elapsed_is_not_claimed_per_frame(self):
        with tempfile.TemporaryDirectory() as td:
            report = diagnose_stutter(make_log(Path(td), [16.66] * 140, elapsed=False))
            self.assertEqual("unknown", report["frame_pacing"]["sampling_quality"])
            self.assertIsNone(report["frame_pacing"]["one_percent_low_fps"])

    def test_read_rejects_missing_header(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "not-mangohud.csv"
            path.write_text("fps,cpu_load\n60,40\n")
            with self.assertRaises(StutterLogError):
                read_mangohud_csv(path)

    def test_invalid_target(self):
        with tempfile.TemporaryDirectory() as td:
            path = make_log(Path(td), [16.66] * 140)
            with self.assertRaises(StutterLogError):
                diagnose_stutter(path, target_fps=-4)

    def test_exotic_untrusted_metadata_discarded(self):
        with tempfile.TemporaryDirectory() as td:
            path = make_log(Path(td), [16.66] * 140, extras="exec_name")
            report = diagnose_stutter(path)
            self.assertNotIn("IGNORE_ME", json.dumps(report))
            self.assertEqual("unavailable", report["coverage"]["shader_compilation_events"])
            self.assertEqual("unknown", report["coverage"]["cause_of_stutter"])

    def test_percentiles(self):
        self.assertEqual(1.0, percentile([1, 2, 3], 0))
        self.assertEqual(2.0, percentile([1, 2, 3], 50))
        self.assertEqual(3.0, percentile([1, 2, 3], 100))

    def test_observer_appid_false_positive_fixed(self):
        self.assertFalse(_appid_seen("gaming-doctor session --appid 381210", "381210"))
        self.assertFalse(_appid_seen("ps aux | grep 381210", "381210"))
        self.assertTrue(_appid_seen("steam -applaunch 381210", "381210"))
        self.assertTrue(_appid_seen("env SteamAppId=381210 proton run", "381210"))
        self.assertTrue(_appid_seen("steam steam://rungameid/381210", "381210"))
        self.assertFalse(_appid_seen("steam -applaunch 13812100", "381210"))

    def test_cli_privacy_contract(self):
        with tempfile.TemporaryDirectory() as td:
            path = make_log(Path(td), [16.667] * 140)
            result = subprocess.run(
                [str(BIN), "stutter", "--file", str(path), "--json"],
                capture_output=True, text=True, check=True, timeout=20)
            d = json.loads(result.stdout)
            self.assertEqual("P12H1", d["phase"])
            self.assertEqual("stutter_doctor", d["mode"])
            self.assertIs(d["read_only"], True)
            self.assertFalse(d["privacy"]["source_path_emitted"])
            self.assertNotIn(td, result.stdout)
            self.assertNotIn("PRIVATE_NAME", result.stdout)
            self.assertIs(d["policy"]["automatic_repairs_allowed"], False)


if __name__ == "__main__":
    unittest.main()
