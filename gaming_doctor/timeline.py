from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

Runner = Callable[[list[str]], tuple[int, str, str]]

PATTERNS = (
    ("steam_overlay", ("gameoverlayui", "steamoverlay")),
    ("gamescope", ("gamescope",)),
    ("gamemode", ("gamemoderun", "gamemoded")),
    ("anti_cheat", ("easyanticheat", "eac_launcher", "battleye", "beservice")),
    ("proton_runtime", ("proton", "pressure-vessel", "pv-bwrap", "steam-runtime")),
    ("wine_runtime", ("wineserver", "wine64", "wine-preloader", "winedevice", "wine")),
    ("steam_client", ("steamwebhelper", "steamservice", "steam")),
)


def _run(argv: list[str]) -> tuple[int, str, str]:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=4, check=False,
                           env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired):
        return 127, "", ""
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def _read(path: Path, binary: bool = False, limit: int = 262144):
    try:
        mode = "rb" if binary else "r"
        with path.open(mode, errors=None if binary else "replace") as fh:
            return fh.read(limit)
    except OSError:
        return b"" if binary else ""


def _ppid(stat: str) -> int | None:
    end = stat.rfind(")")
    if end < 0:
        return None
    parts = stat[end + 1:].strip().split()
    if len(parts) < 2:
        return None
    try:
        return int(parts[1])
    except ValueError:
        return None


def _cmdline(raw: bytes) -> str:
    return " ".join(x.decode(errors="replace") for x in raw.split(b"\0") if x)


def _appid_seen(text: str, appid: str | None) -> bool:
    """Recognize Steam launch markers, not arbitrary numbers in observer commands.

    The observer's `--appid 381210` must never count as a launched game.
    Steam can also carry AppID only in environment variables; that remains
    unobserved here rather than inspecting sensitive /proc/.../environ.
    """
    if not appid or not re.fullmatch(r"[0-9]{1,12}", appid):
        return False
    token = re.escape(appid)
    patterns = (
        rf"(?:^|\s)-applaunch\s+{token}(?=\s|$)",
        rf"(?:^|\s)(?:SteamAppId|SteamGameId|STEAM_COMPAT_APP_ID)={token}(?=\s|$)",
        rf"steam://rungameid/{token}(?=\s|$|[\"'])",
    )
    return any(re.search(pattern, text, re.IGNORECASE) is not None for pattern in patterns)


def classify_process(comm: str, cmdline: str, target: bool = False) -> str | None:
    hay = f"{comm} {cmdline}".casefold()
    for category, patterns in PATTERNS:
        if any(p in hay for p in patterns):
            return category
    return "game_candidate" if target else None


def snapshot_processes(proc_root: Path, appid: str | None, root_pid: int | None,
                       previous_targets: set[int]) -> tuple[dict[int, dict[str, Any]], set[int]]:
    rows: dict[int, dict[str, Any]] = {}
    try:
        entries = list(proc_root.iterdir())
    except OSError:
        entries = []

    for entry in entries:
        if not entry.name.isdigit() or not entry.is_dir():
            continue
        pid = int(entry.name)
        parent = _ppid(str(_read(entry / "stat", limit=8192)))
        if parent is None:
            continue
        comm = str(_read(entry / "comm", limit=512)).strip()
        cmd = _cmdline(_read(entry / "cmdline", binary=True, limit=131072))
        rows[pid] = {
            "ppid": parent,
            "comm": comm,
            "cmdline": cmd,
            "appid_marker": _appid_seen(cmd, appid),
        }

    targets = {pid for pid, row in rows.items() if row["appid_marker"]}
    if root_pid is not None and root_pid in rows:
        targets.add(root_pid)
    targets.update(pid for pid in previous_targets if pid in rows)

    changed = True
    while changed:
        changed = False
        for pid, row in rows.items():
            if pid not in targets and row["ppid"] in targets:
                targets.add(pid)
                changed = True

    for pid, row in rows.items():
        row["target"] = pid in targets
        row["category"] = classify_process(row["comm"], row["cmdline"], row["target"])
    return rows, targets


def aggregate(rows: dict[int, dict[str, Any]], targets: set[int]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    markers = 0
    relevant = 0
    for row in rows.values():
        markers += int(bool(row["appid_marker"]))
        category = row["category"]
        if category is None:
            continue
        relevant += 1
        counts[category] = counts.get(category, 0) + 1
    return {
        "relevant_process_count": relevant,
        "category_counts": dict(sorted(counts.items())),
        "target_lineage_count": len(targets),
        "appid_marker_count": markers,
    }


def diff(previous: dict[str, Any] | None, current: dict[str, Any], t_ms: int) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    if previous is None:
        for category, count in current["category_counts"].items():
            if count:
                events.append({"t_ms": t_ms, "type": "category_observed",
                               "category": category, "from": 0, "to": count})
        if current["target_lineage_count"]:
            events.append({"t_ms": t_ms, "type": "target_lineage_observed",
                           "from": 0, "to": current["target_lineage_count"]})
        if current["appid_marker_count"]:
            events.append({"t_ms": t_ms, "type": "appid_marker_observed",
                           "from": 0, "to": current["appid_marker_count"]})
        return events

    for category in sorted(set(previous["category_counts"]) | set(current["category_counts"])):
        before = previous["category_counts"].get(category, 0)
        after = current["category_counts"].get(category, 0)
        if before != after:
            events.append({"t_ms": t_ms, "type": "category_count_changed",
                           "category": category, "from": before, "to": after})
    for key, event_type in (
        ("target_lineage_count", "target_lineage_count_changed"),
        ("appid_marker_count", "appid_marker_count_changed"),
    ):
        if previous[key] != current[key]:
            events.append({"t_ms": t_ms, "type": event_type,
                           "from": previous[key], "to": current[key]})
    return events


def _pressure(path: Path) -> float | None:
    text = str(_read(path, limit=8192))
    for line in text.splitlines():
        if line.startswith("some "):
            m = re.search(r"\bavg10=([0-9]+(?:\.[0-9]+)?)", line)
            if m:
                return float(m.group(1))
    return None


def _mem_pct(proc_root: Path) -> float | None:
    vals: dict[str, int] = {}
    for line in str(_read(proc_root / "meminfo", limit=65536)).splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        m = re.search(r"(\d+)", value)
        if m:
            vals[key] = int(m.group(1))
    total = vals.get("MemTotal", 0)
    avail = vals.get("MemAvailable", vals.get("MemFree", 0))
    return round(avail / total * 100, 3) if total else None


def _nvidia(runner: Runner) -> dict[str, Any]:
    tool = shutil.which("nvidia-smi")
    if not tool:
        return {"status": "unavailable", "gpu_util_pct": None, "temp_c": None,
                "pstate": "unknown", "vram_used_mib": None}
    rc, out, _ = runner([tool, "--query-gpu=utilization.gpu,temperature.gpu,pstate,memory.used",
                         "--format=csv,noheader,nounits"])
    if rc != 0 or not out:
        return {"status": "fail", "gpu_util_pct": None, "temp_c": None,
                "pstate": "unknown", "vram_used_mib": None}
    parts = [x.strip() for x in out.splitlines()[0].split(",")]
    if len(parts) != 4:
        return {"status": "fail", "gpu_util_pct": None, "temp_c": None,
                "pstate": "unknown", "vram_used_mib": None}

    def num(s: str):
        m = re.search(r"-?[0-9]+(?:\.[0-9]+)?", s)
        return float(m.group(0)) if m else None

    return {"status": "pass", "gpu_util_pct": num(parts[0]), "temp_c": num(parts[1]),
            "pstate": re.sub(r"[^A-Za-z0-9_-]+", "", parts[2])[:16] or "unknown",
            "vram_used_mib": num(parts[3])}


def system_sample(runner: Runner, proc_root: Path) -> dict[str, Any]:
    return {
        "cpu_pressure_some_avg10": _pressure(proc_root / "pressure/cpu"),
        "memory_pressure_some_avg10": _pressure(proc_root / "pressure/memory"),
        "io_pressure_some_avg10": _pressure(proc_root / "pressure/io"),
        "memory_available_pct": _mem_pct(proc_root),
        "nvidia": _nvidia(runner),
    }


def collect_session_timeline(appid: str | None = None, root_pid: int | None = None,
                             duration: float = 0.0, interval: float = 1.0,
                             runner: Runner | None = None,
                             proc_root: Path = Path("/proc")) -> dict[str, Any]:
    run = runner or _run
    duration = max(0.0, min(float(duration), 300.0))
    interval = max(0.1, min(float(interval), 10.0))
    started = time.monotonic()

    samples: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    previous = None
    previous_targets: set[int] = set()

    while True:
        t_ms = int(round((time.monotonic() - started) * 1000))
        rows, targets = snapshot_processes(proc_root, appid, root_pid, previous_targets)
        current = aggregate(rows, targets)
        samples.append({"t_ms": t_ms, **current, "system": system_sample(run, proc_root)})
        events.extend(diff(previous, current, t_ms))
        previous = current
        previous_targets = targets

        elapsed = time.monotonic() - started
        if elapsed >= duration:
            break
        time.sleep(min(interval, max(0.0, duration - elapsed)))

    findings: list[dict[str, str]] = []
    if appid and not any(x["appid_marker_count"] for x in samples):
        findings.append({
            "code": "APPID_RUNTIME_MARKER_NOT_OBSERVED", "severity": "info",
            "classification": "UNKNOWN", "scope": appid,
            "evidence": "Requested Steam AppID was not seen as an exact numeric process marker during capture",
        })
    if root_pid is not None and not any(x["target_lineage_count"] for x in samples):
        findings.append({
            "code": "ROOT_PID_NOT_OBSERVED", "severity": "info",
            "classification": "UNKNOWN", "scope": "target",
            "evidence": "Requested root process was not present during capture",
        })

    milestones = {k: None for k in (
        "steam_client", "proton_runtime", "wine_runtime", "gamescope",
        "steam_overlay", "anti_cheat", "game_candidate"
    )}
    for event in events:
        cat = event.get("category")
        if cat in milestones and event.get("to", 0) > 0 and milestones[cat] is None:
            milestones[cat] = event["t_ms"]

    max_gpu = max((x["system"]["nvidia"]["gpu_util_pct"] for x in samples
                   if isinstance(x["system"]["nvidia"]["gpu_util_pct"], (int, float))), default=None)
    max_cpu = max((x["system"]["cpu_pressure_some_avg10"] for x in samples
                   if isinstance(x["system"]["cpu_pressure_some_avg10"], (int, float))), default=None)

    return {
        "schema_version": 1, "phase": "P12", "read_only": True,
        "capture": {
            "requested_appid": appid or "none",
            "root_pid_supplied": root_pid is not None,
            "duration_requested_s": duration,
            "interval_requested_s": interval,
            "sample_count": len(samples),
            "event_count": len(events),
            "samples": samples,
            "events": events,
            "milestones_first_seen_ms": milestones,
            "max_target_lineage_count": max((x["target_lineage_count"] for x in samples), default=0),
            "max_relevant_process_count": max((x["relevant_process_count"] for x in samples), default=0),
            "max_nvidia_gpu_util_pct": max_gpu,
            "max_cpu_pressure_some_avg10": max_cpu,
        },
        "finding_count": len(findings), "findings": findings,
        "policy": {
            "timeline_is_diagnosis": False,
            "process_presence_proves_game_health": False,
            "single_sample_proves_bottleneck": False,
            "runtime_evidence_can_confirm_preconditions_later": True,
        },
        "privacy": {
            "absolute_paths_emitted": False,
            "process_names_emitted": False,
            "raw_process_command_lines_emitted": False,
            "process_ids_emitted": False,
            "environment_values_collected": False,
            "account_identifiers_collected": False,
            "network_identifiers_collected": False,
            "tokens_collected": False,
        },
    }


def render_text(report: dict[str, Any]) -> str:
    c = report["capture"]
    lines = [
        "LGD_TIMELINE_SCHEMA=1", "LGD_PHASE=P12", "LGD_READ_ONLY=true",
        f"TARGET_APPID={c['requested_appid']}",
        f"ROOT_PID_SUPPLIED={'YES' if c['root_pid_supplied'] else 'NO'}",
        f"TIMELINE_DURATION_S={c['duration_requested_s']:.3f}",
        f"TIMELINE_INTERVAL_S={c['interval_requested_s']:.3f}",
        f"TIMELINE_SAMPLES={c['sample_count']}",
        f"TIMELINE_EVENTS={c['event_count']}",
        f"MAX_TARGET_LINEAGE={c['max_target_lineage_count']}",
        f"MAX_RELEVANT_PROCESSES={c['max_relevant_process_count']}",
        "MAX_NVIDIA_GPU_UTIL_PCT=" + ("unknown" if c["max_nvidia_gpu_util_pct"] is None else f"{c['max_nvidia_gpu_util_pct']:.3f}"),
        "MAX_CPU_PRESSURE_SOME_AVG10=" + ("unknown" if c["max_cpu_pressure_some_avg10"] is None else f"{c['max_cpu_pressure_some_avg10']:.3f}"),
    ]
    for key, value in c["milestones_first_seen_ms"].items():
        lines.append(f"FIRST_{key.upper()}_MS={'not_observed' if value is None else value}")
    for i, sample in enumerate(c["samples"][:60]):
        cats = ",".join(f"{k}:{v}" for k, v in sample["category_counts"].items()) or "none"
        nv = sample["system"]["nvidia"]
        lines.append(
            f"SAMPLE_{i}=t_ms:{sample['t_ms']} relevant:{sample['relevant_process_count']} "
            f"target:{sample['target_lineage_count']} appid_markers:{sample['appid_marker_count']} "
            f"categories:{cats} gpu_util:{nv['gpu_util_pct'] if nv['gpu_util_pct'] is not None else 'unknown'} "
            f"gpu_temp:{nv['temp_c'] if nv['temp_c'] is not None else 'unknown'}"
        )
    for i, event in enumerate(c["events"][:80]):
        lines.append(
            f"EVENT_{i}=t_ms:{event['t_ms']} type:{event['type']} "
            f"category:{event.get('category','none')} from:{event.get('from','unknown')} to:{event.get('to','unknown')}"
        )
    lines.append(f"TIMELINE_FINDINGS={report['finding_count']}")
    for i, f in enumerate(report["findings"][:20]):
        lines.append(f"FINDING_{i}=severity:{f['severity']} code:{f['code']} scope:{f['scope']} class:{f['classification']}")
    lines += [
        "POLICY_TIMELINE_IS_DIAGNOSIS=NO",
        "POLICY_PROCESS_PRESENCE_PROVES_GAME_HEALTH=NO",
        "POLICY_SINGLE_SAMPLE_PROVES_BOTTLENECK=NO",
        "PRIVACY_ABSOLUTE_PATHS_EMITTED=NO",
        "PRIVACY_PROCESS_NAMES_EMITTED=NO",
        "PRIVACY_RAW_PROCESS_COMMAND_LINES_EMITTED=NO",
        "PRIVACY_PROCESS_IDS_EMITTED=NO",
        "PRIVACY_ENVIRONMENT_VALUES_COLLECTED=NO",
        "P12_SESSION_TIMELINE=PASS",
    ]
    return "\n".join(lines) + "\n"
