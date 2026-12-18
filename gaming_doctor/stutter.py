"""Read-only, evidence-gated MangoHud frametime diagnostics.

Public output intentionally excludes filename, metadata preamble, raw log rows,
account identity, hardware serials, and absolute paths.
"""
from __future__ import annotations

import csv
import math
import statistics
from pathlib import Path
from typing import Any

MAX_LOG_BYTES = 64 * 1024 * 1024
MAX_ROWS = 750_000
MAX_HEADER_LINES = 128
COLUMNS = (
    "fps", "frametime", "elapsed", "cpu_load", "gpu_load", "cpu_temp",
    "gpu_temp", "gpu_core_clock", "gpu_power", "gpu_vram_used",
    "ram_used", "swap_used", "io_read", "io_write",
)


class StutterLogError(ValueError):
    """Safe, path-free failure message for malformed/unavailable logs."""


def _number(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        num = float(value.strip())
    except (ValueError, AttributeError, TypeError):
        return None
    return num if math.isfinite(num) else None


def percentile(sorted_values: list[float], percent: float) -> float | None:
    """Interpolated percentile in the inclusive [0, 100] range."""
    if not sorted_values:
        return None
    pos = (len(sorted_values) - 1) * (percent / 100.0)
    low = int(pos)
    high = min(low + 1, len(sorted_values) - 1)
    ratio = pos - low
    return round(sorted_values[low] * (1 - ratio) + sorted_values[high] * ratio, 3)


def _round(value: float | None, ndigits: int = 3) -> float | None:
    return round(value, ndigits) if value is not None else None


def read_mangohud_csv(path: Path) -> tuple[list[dict[str, float | None]], dict[str, Any]]:
    """Skip device preamble; parse only known numeric CSV columns.

    `frametime` is milliseconds and `elapsed` is nanoseconds per upstream logs.
    Reject unbounded files, missing frametime, and malformed/dangerous CSV values.
    """
    try:
        if not path.is_file():
            raise StutterLogError("STUTTER_INPUT_NOT_FILE")
        if path.stat().st_size > MAX_LOG_BYTES:
            raise StutterLogError("STUTTER_LOG_TOO_LARGE")
    except OSError:
        raise StutterLogError("STUTTER_LOG_UNREADABLE") from None

    records: list[dict[str, float | None]] = []
    invalid = 0
    preamble = 0
    header: list[str] | None = None
    with_header_elapsed = False
    raw_total = 0
    try:
        with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as handle:
            reader = csv.reader(handle)
            for line in reader:
                raw_total += 1
                if raw_total > MAX_ROWS + MAX_HEADER_LINES + 1:
                    raise StutterLogError("STUTTER_TOO_MANY_ROWS")
                if header is None:
                    normalized = [x.strip().lower() for x in line]
                    if "fps" in normalized and "frametime" in normalized:
                        # MangoHud has a metadata preamble; the only accepted
                        # data header names are fixed, no uncontrolled fields.
                        header = normalized
                        with_header_elapsed = "elapsed" in normalized
                        continue
                    preamble += 1
                    if preamble > MAX_HEADER_LINES:
                        raise StutterLogError("STUTTER_FRAMETIME_HEADER_NOT_FOUND")
                    continue

                if not line or all(not x.strip() for x in line):
                    continue
                if len(line) != len(header):
                    invalid += 1
                    continue
                values: dict[str, float | None] = {}
                for key, raw in zip(header, line):
                    if key in COLUMNS:
                        values[key] = _number(raw)
                ft = values.get("frametime")
                if ft is None or not (0 < ft <= 10000):
                    invalid += 1
                    continue
                if with_header_elapsed:
                    elapsed = values.get("elapsed")
                    if elapsed is None or elapsed < 0:
                        invalid += 1
                        continue
                records.append(values)
    except (OSError, UnicodeError, csv.Error):
        raise StutterLogError("STUTTER_LOG_UNREADABLE") from None

    if header is None:
        raise StutterLogError("STUTTER_FRAMETIME_HEADER_NOT_FOUND")
    if not records:
        raise StutterLogError("STUTTER_NO_VALID_SAMPLES")
    return records, {
        "valid_samples": len(records),
        "invalid_rows": invalid,
        "metadata_lines_ignored": preamble,
        "columns_available": sorted(x for x in set(header) if x in COLUMNS),
    }


def _sampling_quality(records: list[dict[str, float | None]]) -> tuple[str, float | None]:
    elapsed = [r.get("elapsed") for r in records]
    if len(elapsed) < 30 or any(x is None for x in elapsed):
        return "unknown", None
    deltas = [float(b - a) / 1e6 for a, b in zip(elapsed, elapsed[1:]) if b > a]
    if len(deltas) < (len(records) - 1) * 0.9:
        return "inconsistent_timestamps", None
    median_step_ms = statistics.median(deltas)
    median_ft_ms = statistics.median(float(r["frametime"]) for r in records)
    if median_ft_ms <= 0:
        return "unknown", None
    ratio = median_step_ms / median_ft_ms
    # A temporal stride much greater than an observed frametime indicates
    # a sampled subset rather than a complete present stream.
    if ratio >= 1.6:
        return "sampled", round(ratio, 3)
    if 0.6 <= ratio <= 1.6:
        return "per_frame_likely", round(ratio, 3)
    return "inconsistent_timestamps", round(ratio, 3)


def _metric(records: list[dict[str, float | None]], key: str) -> dict[str, float | int | None]:
    values = [float(v) for r in records if (v := r.get(key)) is not None]
    if not values:
        return {"samples": 0, "median": None, "p95": None, "min": None, "max": None}
    values.sort()
    return {
        "samples": len(values),
        "median": percentile(values, 50),
        "p95": percentile(values, 95),
        "min": _round(values[0]),
        "max": _round(values[-1]),
    }


def _association(records: list[dict[str, float | None]], spike_indices: set[int], key: str) -> dict[str, Any]:
    """Descriptive contrast only, not root cause/correlation proof."""
    spike = [r[key] for i, r in enumerate(records) if i in spike_indices and r.get(key) is not None]
    normal = [r[key] for i, r in enumerate(records) if i not in spike_indices and r.get(key) is not None]
    if len(spike) < 3 or len(normal) < 20:
        return {"status": "insufficient_samples", "metric": key, "spike_median": None,
                "non_spike_median": None, "delta": None}
    sm = float(statistics.median(spike))
    nm = float(statistics.median(normal))
    # Sensors update slower than frame telemetry; don't treat repeated values
    # in consecutive frames as independent observations.
    unique_values = len({round(float(r[key]), 3) for r in records if r.get(key) is not None})
    if unique_values < 4:
        return {"status": "insufficient_variation", "metric": key, "spike_median": None,
                "non_spike_median": None, "delta": None}
    return {"status": "descriptive_only", "metric": key, "spike_median": _round(sm),
            "non_spike_median": _round(nm), "delta": _round(sm - nm)}


def diagnose_stutter(path: Path, target_fps: float | None = None) -> dict[str, Any]:
    if target_fps is not None and not (10 <= target_fps <= 1000 and math.isfinite(target_fps)):
        raise StutterLogError("STUTTER_INVALID_TARGET_FPS")
    records, parsed = read_mangohud_csv(path)
    frametimes = [float(r["frametime"]) for r in records]
    sorted_ft = sorted(frametimes)
    median = float(statistics.median(frametimes))
    threshold = max(median * 2.0, median + 8.0)
    # If explicitly supplied, expected budget is evidence context only.
    frame_budget = 1000.0 / target_fps if target_fps else None
    spike_indices = {i for i, ft in enumerate(frametimes) if ft > threshold}
    bursts: list[dict[str, Any]] = []
    start: int | None = None
    for i in range(len(frametimes) + 1):
        is_spike = i < len(frametimes) and i in spike_indices
        if is_spike and start is None:
            start = i
        elif not is_spike and start is not None:
            end = i - 1
            bursts.append({"start_sample": start, "end_sample": end,
                           "spike_samples": end - start + 1,
                           "peak_frametime_ms": _round(max(frametimes[start:i]))})
            start = None

    quality, stride_ratio = _sampling_quality(records)
    lows: dict[str, float | None] = {"one_percent_low_fps": None, "point_one_percent_low_fps": None}
    if quality == "per_frame_likely":
        n = len(sorted_ft)
        worst_one_pct = sorted_ft[-max(1, math.ceil(n * 0.01)):]
        worst_point_one = sorted_ft[-max(1, math.ceil(n * 0.001)):]
        lows = {
            "one_percent_low_fps": _round(1000.0 / statistics.mean(worst_one_pct)),
            "point_one_percent_low_fps": _round(1000.0 / statistics.mean(worst_point_one)),
        }

    elapsed = [r.get("elapsed") for r in records]
    log_elapsed_ms = None
    if all(x is not None for x in elapsed) and len(elapsed) >= 2:
        if float(elapsed[-1]) >= float(elapsed[0]):
            log_elapsed_ms = _round((float(elapsed[-1]) - float(elapsed[0])) / 1e6)

    signals = {k: _metric(records, k) for k in (
        "cpu_load", "gpu_load", "cpu_temp", "gpu_temp", "gpu_core_clock",
        "gpu_power", "gpu_vram_used", "ram_used", "swap_used", "io_read", "io_write",
    )}
    associations = {
        key: _association(records, spike_indices, key)
        for key in ("cpu_load", "gpu_load", "gpu_core_clock", "gpu_temp")
    }
    channels = {
        "frametime": "observed",
        "sampling_granularity": quality,
        "cpu_load": "observed" if signals["cpu_load"]["samples"] else "unavailable",
        "gpu_load": "observed" if signals["gpu_load"]["samples"] else "unavailable",
        "gpu_clock": "observed" if signals["gpu_core_clock"]["samples"] else "unavailable",
        "gpu_temperature": "observed" if signals["gpu_temp"]["samples"] else "unavailable",
        "shader_compilation_events": "unavailable",
        "audio_xruns": "unavailable",
        "game_window_present": "unavailable",
        "selected_gpu_attribution": "unavailable",
        "cause_of_stutter": "unknown",
    }
    classifications = []
    if spike_indices:
        classifications.append({"code": "FRAME_PACING_SPIKES_OBSERVED", "classification": "OBSERVED",
                                "evidence": f"{len(spike_indices)} samples exceeded median-relative threshold",
                                "root_cause": "UNKNOWN"})
    if quality != "per_frame_likely":
        classifications.append({"code": "FRAME_SAMPLE_GRANULARITY_LIMITED", "classification": "UNKNOWN",
                                "evidence": "Capture is sampled, too short, or lacks reliable frame-by-frame elapsed timestamps",
                                "root_cause": "UNKNOWN"})

    return {
        "schema_version": 1,
        "phase": "P12H1",
        "mode": "stutter_doctor",
        "read_only": True,
        "source": {"type": "mangohud_csv", **parsed, "elapsed_span_ms": log_elapsed_ms},
        "frame_pacing": {
            "median_ms": _round(median),
            "p95_ms": percentile(sorted_ft, 95),
            "p99_ms": percentile(sorted_ft, 99),
            "p99_9_ms": percentile(sorted_ft, 99.9),
            "max_ms": _round(sorted_ft[-1]),
            "average_fps_from_frametimes": _round(1000.0 / statistics.mean(frametimes)),
            **lows,
            "target_fps": _round(target_fps) if target_fps is not None else None,
            "frame_budget_ms": _round(frame_budget),
            "spike_rule": "frametime_ms > max(2*median_ms, median_ms+8)",
            "spike_threshold_ms": _round(threshold),
            "spike_sample_count": len(spike_indices),
            "spike_sample_pct": _round(100.0 * len(spike_indices) / len(frametimes)),
            "burst_count": len(bursts),
            "burst_examples": bursts[:20],
            "sampling_quality": quality,
            "elapsed_to_frametime_stride_ratio": stride_ratio,
            "low_fps_statistics_valid": quality == "per_frame_likely",
        },
        "signals": signals,
        "spike_associations": associations,
        "coverage": channels,
        "finding_count": len(classifications),
        "findings": classifications,
        "policy": {
            "stutter_observed_is_root_cause": False,
            "sensor_association_is_causation": False,
            "sampling_without_elapsed_is_per_frame": False,
            "automatic_repairs_allowed": False,
        },
        "privacy": {
            "source_filename_emitted": False,
            "source_path_emitted": False,
            "device_metadata_emitted": False,
            "raw_log_rows_emitted": False,
            "account_identifiers_emitted": False,
        },
    }


def render_text(report: dict[str, Any]) -> str:
    p = report["frame_pacing"]
    src = report["source"]
    lines = [
        "LGD_STUTTER_SCHEMA=1", "LGD_PHASE=P12H1", "LGD_MODE=stutter_doctor",
        "LGD_READ_ONLY=true",
        f"FRAMETIME_SAMPLES={src['valid_samples']}",
        f"INVALID_ROWS={src['invalid_rows']}",
        f"SAMPLING_QUALITY={p['sampling_quality']}",
        f"FRAMETIME_MEDIAN_MS={p['median_ms']}",
        f"FRAMETIME_P95_MS={p['p95_ms']}",
        f"FRAMETIME_P99_MS={p['p99_ms']}",
        f"FRAMETIME_P99_9_MS={p['p99_9_ms']}",
        f"FRAMETIME_MAX_MS={p['max_ms']}",
        f"AVERAGE_FPS={p['average_fps_from_frametimes']}",
        f"ONE_PERCENT_LOW_FPS={p['one_percent_low_fps'] if p['low_fps_statistics_valid'] else 'UNAVAILABLE'}",
        f"POINT_ONE_PERCENT_LOW_FPS={p['point_one_percent_low_fps'] if p['low_fps_statistics_valid'] else 'UNAVAILABLE'}",
        f"STUTTER_THRESHOLD_MS={p['spike_threshold_ms']}",
        f"STUTTER_SPIKES={p['spike_sample_count']}",
        f"STUTTER_SPIKE_PCT={p['spike_sample_pct']}",
        f"STUTTER_BURSTS={p['burst_count']}",
    ]
    for key, status in report["coverage"].items():
        lines.append(f"COVERAGE_{key.upper()}={status.upper()}")
    lines += [
        f"STUTTER_FINDINGS={report['finding_count']}",
        "ROOT_CAUSE=UNKNOWN",
        "AUTOMATIC_REPAIRS=NO",
        "PRIVACY_LOG_PATH_EMITTED=NO",
        "PRIVACY_DEVICE_METADATA_EMITTED=NO",
        "P12H1_STUTTER_DOCTOR=PASS",
    ]
    return "\n".join(lines) + "\n"
