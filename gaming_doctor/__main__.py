from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import __version__
from .facts import collect_facts, render_text as render_facts_text
from .steam import collect_steam_state, render_text as render_steam_text
from .packaging import collect_packaging_state, render_text as render_packaging_text
from .gpu import collect_gpu_state, render_text as render_gpu_text
from .display import collect_display_state, render_text as render_display_text
from .performance import collect_performance_state, render_text as render_performance_text
from .audio import collect_audio_state, render_text as render_audio_text
from .input import collect_input_state, render_text as render_input_text
from .storage import collect_storage_state, render_text as render_storage_text
from .launchers import collect_launcher_state, render_text as render_launcher_text
from .knowledge import collect_knowledge_state, render_text as render_knowledge_text
from .timeline import collect_session_timeline, render_text as render_timeline_text
from .stutter import StutterLogError, diagnose_stutter, render_text as render_stutter_text


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gaming-doctor",
        description="Evidence-driven Linux gaming diagnostics. P12H1 Stutter Doctor remains read-only.",
    )
    p.add_argument("--version", action="version", version=f"gaming-doctor {__version__} (P12H1)")
    sub = p.add_subparsers(dest="command")

    facts = sub.add_parser("facts", help="Collect the read-only system gaming baseline")
    facts.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    steam = sub.add_parser("steam", help="Inspect Steam libraries, Proton tools and prefixes")
    steam.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    packaging = sub.add_parser(
        "packaging",
        help="Inspect native/Flatpak Steam packaging and sandbox boundaries",
    )
    packaging.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    gpu = sub.add_parser(
        "gpu",
        help="Inspect GPU binding, Vulkan enumeration, ICDs and 32-bit runtime readiness",
    )
    gpu.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    display = sub.add_parser(
        "display",
        help="Inspect Wayland/X11, compositor outputs, DRM connectors, scaling, refresh, HDR/VRR and Gamescope",
    )
    display.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    performance = sub.add_parser(
        "performance",
        help="Inspect CPU frequency policy, pressure, memory, thermal, power and GPU performance telemetry",
    )
    performance.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    audio = sub.add_parser(
        "audio",
        help="Inspect PipeWire/WirePlumber, endpoints, Bluetooth profiles, clock settings and recent xrun evidence",
    )
    audio.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    input_parser = sub.add_parser(
        "input",
        help="Inspect gamepads, event/hidraw/uinput access, udev boundaries and device batteries",
    )
    input_parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    storage = sub.add_parser(
        "storage",
        help="Inspect filesystem semantics, mount flags, free space and Steam library storage boundaries",
    )
    storage.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    launchers = sub.add_parser(
        "launchers",
        help="Inspect Heroic/Lutris installation, runner metadata, prefix/executable targets and helper tools",
    )
    launchers.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    knowledge = sub.add_parser(
        "knowledge",
        help="Match installed Steam games to evidence-linked game knowledge packs without diagnosing them",
    )
    knowledge.add_argument("--appid", help="Optional numeric Steam AppID to inspect")
    knowledge.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    session = sub.add_parser(
        "session",
        help="Capture a privacy-safe live gaming runtime timeline",
    )
    session.add_argument("--appid", help="Optional numeric Steam AppID to follow")
    session.add_argument("--pid", type=int, help="Optional positive root PID to follow with descendants")
    session.add_argument("--duration", type=float, default=0.0, help="Capture duration in seconds (0-300)")
    session.add_argument("--interval", type=float, default=1.0, help="Sample interval in seconds (0.1-10)")
    session.add_argument("--json", action="store_true", help="Emit machine-readable JSON")

    stutter = sub.add_parser(
        "stutter",
        help="Analyze an existing MangoHud frametime log for spikes without changing game settings",
    )
    stutter.add_argument("--file", required=True, help="Existing MangoHud CSV file (never included in output)")
    stutter.add_argument("--target-fps", type=float, help="Optional expected FPS for budget context")
    stutter.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    return p


def main() -> int:
    p = parser()
    args = p.parse_args()
    if args.command is None:
        p.print_help()
        return 0
    if args.command == "facts":
        report = collect_facts()
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if args.json else render_facts_text(report), end="\n" if args.json else "")
        return 0
    if args.command == "steam":
        report = collect_steam_state()
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if args.json else render_steam_text(report), end="\n" if args.json else "")
        return 0
    if args.command == "packaging":
        report = collect_packaging_state()
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if args.json else render_packaging_text(report), end="\n" if args.json else "")
        return 0
    if args.command == "gpu":
        report = collect_gpu_state()
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if args.json else render_gpu_text(report), end="\n" if args.json else "")
        return 0
    if args.command == "display":
        report = collect_display_state()
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if args.json else render_display_text(report), end="\n" if args.json else "")
        return 0
    if args.command == "performance":
        report = collect_performance_state()
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if args.json else render_performance_text(report), end="\n" if args.json else "")
        return 0
    if args.command == "audio":
        report = collect_audio_state()
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if args.json else render_audio_text(report), end="\n" if args.json else "")
        return 0
    if args.command == "input":
        report = collect_input_state()
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if args.json else render_input_text(report), end="\n" if args.json else "")
        return 0
    if args.command == "storage":
        report = collect_storage_state()
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if args.json else render_storage_text(report), end="\n" if args.json else "")
        return 0
    if args.command == "launchers":
        report = collect_launcher_state()
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if args.json else render_launcher_text(report), end="\n" if args.json else "")
        return 0
    if args.command == "knowledge":
        if args.appid is not None and not args.appid.isdigit():
            p.error("--appid must contain digits only")
        report = collect_knowledge_state(args.appid)
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if args.json else render_knowledge_text(report), end="\n" if args.json else "")
        return 0
    if args.command == "session":
        if args.appid is not None and not args.appid.isdigit():
            p.error("--appid must contain digits only")
        if args.pid is not None and args.pid <= 0:
            p.error("--pid must be positive")
        if not (0.0 <= args.duration <= 300.0):
            p.error("--duration must be between 0 and 300 seconds")
        if not (0.1 <= args.interval <= 10.0):
            p.error("--interval must be between 0.1 and 10 seconds")
        report = collect_session_timeline(args.appid, args.pid, args.duration, args.interval)
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if args.json else render_timeline_text(report), end="\n" if args.json else "")
        return 0
    if args.command == "stutter":
        try:
            report = diagnose_stutter(Path(args.file), args.target_fps)
        except StutterLogError as exc:
            p.exit(2, f"STUTTER_ERROR={exc}\n")
        print(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if args.json else render_stutter_text(report), end="\n" if args.json else "")
        return 0
    p.error("unsupported command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
