# P12H1 — Stutter Doctor, evidence first

This is an additive hardening patch after P12. It does **not** advance the frozen 23-phase roadmap.

## Why

P12's raw `--appid` number occurred in its own process command line. Its broad number matcher could
incorrectly identify the diagnostic command itself as the game. P12H1 accepts only recognized Steam
launch markers (`-applaunch`, `SteamAppId=`, `SteamGameId=`, `STEAM_COMPAT_APP_ID=`, and
`steam://rungameid/`) and excludes generic `--appid` references. This deliberately prefers
**UNKNOWN / not observed** to a false positive. Use `session --pid` for an explicitly selected process.

## Read-only MangoHud capture analysis

```shell
./bin/gaming-doctor stutter --file /path/to/MangoHud-log.csv
./bin/gaming-doctor stutter --file /path/to/MangoHud-log.csv --json
```

Use a **per-game** MangoHud capture with the overlay's built-in FPS logging. Configure an output
folder and `log_interval=0` for per-frame logging, and toggle logging using `Shift_L+F2`.
Do not set MangoHud globally; the measurement overlay itself can alter frametimes. A/B testing
with overlay enabled versus disabled belongs in P14.

The parser supports the standard MangoHud CSV metadata preamble, followed by an `fps,frametime,...`
header and numeric frame rows. `frametime` is interpreted in milliseconds and `elapsed` in nanoseconds.
If the capture lacks elapsed timestamps, is too short, or shows downsampled frames, **1% and 0.1%
low FPS are deliberately unavailable**, rather than misrepresented as per-frame metrics.

Stutter spikes are presently a transparent heuristic: `frametime > max(2 × median, median + 8 ms)`.
The report includes median, p95, p99, p99.9, worst frame, spike/burst counts, and optional descriptive
CPU/GPU sensor contrasts. A stutter spike proves irregular **recorded frame pacing**, not shader
compilation, CPU bottleneck, GPU starvation, anti-cheat failure, audio xruns, or their causality.

## Observability matrix

The report marks each diagnostic channel as `observed`, `unavailable`, `unknown`, `sampled`, or
`per_frame_likely`. Shader compilation, window attribution, selected GPU identity, and audio xruns
remain explicitly unavailable in this phase. Later P12 hardening and P13–P15 will establish causal
cross-layer attribution using independent evidence and controlled A/B runs.

Privacy: no CSV filename, source path, account identifier, machine metadata preamble, or raw log row is
emitted. Input is capped to 64 MiB / 750,000 rows. The analyzer never edits MangoHud or game settings.
