#!/usr/bin/env python3
"""P12H1 synthetic fixture and privacy/observability contract validator."""
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bin" / "gaming-doctor"

with tempfile.TemporaryDirectory(prefix="lgd-stutter-private-") as temp:
    path = Path(temp) / "USER_NAME_SECRET_GAME.csv"
    rows = [
        "os,cpu,gpu,ram,kernel,driver",
        "user@secret-host,ID_SECRET,GPU_ID_SECRET,123,private-kernel,private-driver",
        "fps,frametime,cpu_load,gpu_load,gpu_temp,gpu_core_clock,elapsed",
    ]
    elapsed_ns = 0
    for i in range(180):
        ft = 48.0 if i in (75, 76, 130) else 8.333
        elapsed_ns += round(ft * 1_000_000)
        rows.append(f"{1000 / ft:.5f},{ft:.4f},{40+i%8},{50+i%12},65,1700,{elapsed_ns}")
    path.write_text("\n".join(rows) + "\n")
    proc = subprocess.run([str(BIN), "stutter", "--file", str(path), "--json"],
                          capture_output=True, text=True, timeout=20)
    if proc.returncode:
        raise SystemExit("P12H1_VALIDATION=FAIL reason=cli_failed")
    report = json.loads(proc.stdout)
    assert report["schema_version"] == 1
    assert report["phase"] == "P12H1"
    assert report["mode"] == "stutter_doctor"
    assert report["read_only"] is True
    assert report["source"]["valid_samples"] == 180
    assert report["frame_pacing"]["spike_sample_count"] == 3
    assert report["frame_pacing"]["burst_count"] == 2
    assert report["frame_pacing"]["sampling_quality"] == "per_frame_likely"
    assert report["frame_pacing"]["one_percent_low_fps"] is not None
    assert report["coverage"]["shader_compilation_events"] == "unavailable"
    assert report["coverage"]["cause_of_stutter"] == "unknown"
    assert report["policy"]["automatic_repairs_allowed"] is False
    assert report["policy"]["sensor_association_is_causation"] is False
    assert all(value is False for value in report["privacy"].values())
    for secret in (temp, "USER_NAME_SECRET", "user@secret-host", "GPU_ID_SECRET", "private-driver"):
        assert secret not in proc.stdout

print("P12H1_CLI=PASS")
print("P12H1_SYNTHETIC_STUTTER_DETECTION=PASS")
print("P12H1_SAMPLED_LOW_FPS_GATING=PASS")
print("P12H1_COVERAGE_MATRIX=PASS")
print("P12H1_PRIVACY=PASS")
print("P12H1_VALIDATION=PASS")
