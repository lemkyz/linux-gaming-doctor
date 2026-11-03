# P12 — Session Timeline Engine

P12 is the first runtime-observation phase.

It samples the live Linux gaming stack and turns process-state changes into a privacy-safe timeline.
The capture can optionally focus on a Steam AppID or explicit root PID and follows descendants while
they remain alive.

Collected evidence includes aggregate Steam/Proton/Wine/Gamescope/GameMode/overlay/anti-cheat transitions,
target-lineage size, Linux PSI pressure, memory availability and NVIDIA utilization/temperature snapshots.

P12 does not emit PIDs, process names, raw command lines, absolute paths, environment values, account
identifiers or tokens. Process presence is evidence, not proof that graphics/audio/window initialization
succeeded, and one utilization sample is never enough to diagnose a bottleneck.

Examples:

```bash
./bin/gaming-doctor session --duration 0
./bin/gaming-doctor session --appid 381210 --duration 20 --interval 1
```
