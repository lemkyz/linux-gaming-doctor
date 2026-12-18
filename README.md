# Linux Gaming Doctor

**Don't tweak. Diagnose.**

Linux Gaming Doctor is an evidence-driven troubleshooting and repair layer for Linux gaming.
It is designed to answer a harder question than “which launch option should I paste?”:

> **What actually broke, at which boundary, and what is the smallest safe action that fixes it?**

The project starts from a canonical corpus of real-world Linux gaming failure modes and builds a diagnostic graph around them.

## Principles

- **Observe before changing anything.**
- **No placebo tweaks.** A repair is recommended only when its precondition is observed.
- **Boundary-aware diagnosis.** Host → sandbox → launcher → runtime → prefix → game → compositor → audio/input/output.
- **Differential testing.** Compare working vs failing states instead of guessing.
- **Every mutation is reversible.** Plan → snapshot → apply → verify → keep/rollback.
- **“Upstream / unsupported” is a valid successful diagnosis.**
- **Privacy by default.** Reports must scrub usernames, home paths, serials, MAC/IP addresses and tokens.

## Roadmap

P00 Corpus + schemas  
P01 System Facts  
P02 Steam/Proton  
P03 Packaging/Flatpak  
P04 GPU/Vulkan  
P05 Display/Wayland  
P06 Performance  
P07 Audio  
P08 Input  
P09 Storage  
P10 Launcher/Heroic/Lutris  
P11 Game Knowledge  
P12 Session Timeline  
P13 Last-Known-Good  
P14 Differential A/B  
P15 Interference Engine  
P16 Repair Planner  
P17 Transaction/Rollback  
P18 Upstream Classifier  
P19 Privacy Report  
P20 GUI/CLI  
P21 Fedora acceptance  
P22 Linux distro expansion

## P00

P00 freezes the diagnostic vocabulary and corpus shape before implementation. Every later detector must be able to point to evidence using this schema.

Validate the repository with:

```bash
python3 tools/validate_corpus.py
python3 -m unittest discover -s tests -v
```

## P01 — System Facts Engine

The first executable collector is deliberately read-only:

```bash
./bin/gaming-doctor facts
./bin/gaming-doctor facts --json
```

It inventories host/session/CPU/GPU/Vulkan/Steam/filesystem/audio/input/security/power state without collecting hostname, username, hardware serials, network identifiers or the user's home path.

P01 is a **facts layer**, not a diagnosis layer. Later phases consume these observations before deciding whether a fault condition actually exists.

## P02 — Steam + Proton health map

P02 adds a read-only compatibility-stack view:

```bash
./bin/gaming-doctor steam
./bin/gaming-doctor steam --json
```

It discovers Steam installations/libraries, installed app manifests, Proton/custom compatibility tools,
compatibility-tool selection, compatdata/prefix integrity and filesystem risk boundaries. It never
silently deletes a prefix or switches Proton versions. P02 only creates evidence for later differential
tests and transactional repairs.

## P03 — Packaging + Flatpak boundary map

P03 adds a read-only packaging/sandbox view:

```bash
./bin/gaming-doctor packaging
./bin/gaming-doctor packaging --json
```

It distinguishes native Steam from the Steam Flatpak, inventories sandbox capabilities without leaking
filesystem paths or environment values, checks configured external-library visibility, and correlates
an NVIDIA host driver with the Flatpak GL/GL32 runtime extensions that must match it. P03 never changes
Flatpak overrides, installs runtimes or rewrites Steam configuration.

## P04 — GPU + Vulkan diagnostic map

P04 adds the read-only GPU/Vulkan boundary view:

```bash
./bin/gaming-doctor gpu
./bin/gaming-doctor gpu --json
```

It distinguishes PCI/kernel-driver health from Vulkan enumeration, DRM render-node access, Fedora/RPM
32-bit Vulkan readiness and the NVIDIA kernel/userspace version boundary. On hybrid systems it also
records whether `switcherooctl` can see the GPU topology. No driver, package, PRIME/offload or Vulkan
configuration is changed.

## P05 — Display + Wayland diagnostic map

P05 adds a read-only display/session view:

```bash
./bin/gaming-doctor display
./bin/gaming-doctor display --json
```

It separates physical DRM connectors from compositor-level output state, recording current resolution,
refresh, scaling/fractional scaling, HDR/VRR state when exposed, XWayland presence and Gamescope context.
It intentionally does **not** treat fractional scaling, mixed refresh rates, HDR or VRR as faults by
themselves. EDID payloads and display serials are never collected.

## P06 — Performance diagnostic snapshot

P06 adds a read-only performance-state view:

```bash
./bin/gaming-doctor performance
./bin/gaming-doctor performance --json
```

It records CPU frequency policy, boost state, load, Linux PSI pressure, memory/swap pressure, thermal-zone snapshots, laptop power state, NVIDIA utilization/temperature/clocks/power telemetry, and GameMode/MangoHud availability. P06 treats one-time utilization, governors and temperatures as evidence context rather than proof of a bottleneck; later timeline and differential phases correlate these signals with actual game frametime.

## P07 — Audio diagnostic map

P07 adds a read-only PipeWire/WirePlumber audio view:

```bash
./bin/gaming-doctor audio
./bin/gaming-doctor audio --json
```

It records service/runtime health, sink/source availability, transport and sample-rate classes,
Bluetooth profile context, PipeWire clock/quantum settings, and aggregate recent xrun evidence.
Endpoint names, Bluetooth addresses, device descriptions and raw journal lines are deliberately
excluded from reports.

## P08 — Input / controller diagnostic map

P08 adds a read-only controller/input view:

```bash
./bin/gaming-doctor input
./bin/gaming-doctor input --json
```

It classifies event devices without emitting human-readable device names, checks gamepad event-node
access, hidraw and uinput boundaries, Steam-named udev rules, `/run/udev/data` availability and
device-scope batteries. Vendor/product IDs remain available for compatibility-rule matching.

## P09 — Storage / filesystem diagnostic map

P09 adds a read-only storage view:

```bash
./bin/gaming-doctor storage
./bin/gaming-doctor storage --json
```

It classifies host and Steam-library filesystems, reduces mount options to safe capability flags,
measures free space/inodes, separates game-data storage from compatdata storage, and records
privacy-safe path-length metrics. It never creates a probe file, moves a prefix, or remounts a disk.

## P10 — Launcher / Heroic / Lutris boundary map

P10 adds a read-only non-Steam launcher view:

```bash
./bin/gaming-doctor launchers
./bin/gaming-doctor launchers --json
```

It discovers Heroic and Lutris across native/Flatpak installs, checks privacy-safe installed/config
semantics, validates configured absolute install/prefix/executable targets, distinguishes ELF from PE
executables when locally resolvable, inventories UMU/Wine helpers, and watches Heroic log storage size.
Configured-runner versus actually-executed-runner comparison remains reserved for session tracing.

## P11 — Game knowledge engine

P11 adds evidence-linked declarative game knowledge:

```bash
./bin/gaming-doctor knowledge
./bin/gaming-doctor knowledge --appid 381210
./bin/gaming-doctor knowledge --json
```

Game packs reference canonical corpus cases instead of copying their authority. A pack match is only a
candidate: even exact confirmed knowledge still needs observed preconditions before diagnosis, and
`REPORTED` / `UNCONFIRMED` cases can never authorize an automatic repair.

## P12 — Session timeline engine

P12 adds privacy-safe live runtime observation:

```bash
./bin/gaming-doctor session --duration 0
./bin/gaming-doctor session --appid 381210 --duration 20 --interval 1
```

It tracks aggregate Steam/Proton/Wine/Gamescope/GameMode/overlay/anti-cheat transitions, target process
lineage and lightweight pressure/GPU signals. PIDs, process names, raw command lines and environment
values are not emitted. Runtime presence is evidence, not diagnosis.

## P12H1 — Stutter Doctor (frame-pacing evidence)

Analyze a previously captured MangoHud CSV **locally**:

```bash
./bin/gaming-doctor stutter --file /path/to/log.csv
./bin/gaming-doctor stutter --file /path/to/log.csv --json
```

This read-only module measures frametime percentiles, frame pacing spikes and consecutive spike bursts.
A proper per-frame capture with elapsed timestamps is required for reliable 1% / 0.1% low FPS.
It does not infer shader compilation, selected GPU, thermal throttling or audio problems from a single
metric. Missing observability channels are explicitly reported, and source paths/metadata are not printed.

P12H1 also fixes an AppID false-positive: a diagnostic command's own `--appid` option no longer counts
as evidence of a Steam game process. This is a hardening patch, not a new phase in the 23-phase roadmap.
