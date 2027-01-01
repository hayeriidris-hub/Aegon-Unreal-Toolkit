# Aegon Unreal Toolkit

A free, independent, open-source command-line diagnostic toolkit for Unreal Engine projects, designed for developers working on modest hardware. Not affiliated with Epic Games.

**Status: v0.1.0 — early release.** No Unreal Editor plugin installation, paid service, API key, or network connection is required. Python 3.9+ required.

## Features

- Read project descriptor and enabled explicitly listed plugins.
- Inventory Unreal asset package files and identify the largest files (disk size, not VRAM).
- Inspect selected rendering settings in project INI files, including RHI, shader target, ray tracing, GI, shadows and anti-aliasing.
- Scan recent Unreal logs for possible shader, build, asset, memory/device and crash indicators.
- Report operating system, logical CPUs and available disk space; attempt Windows GPU/driver detection via PowerShell.
- Analyze per-frame timing CSV data (average FPS, median, p95/p99 frame time and slow-frame percentages).
- Optional JSON reports; no project edits or automatic optimization.

## Quick start

On Windows install Python 3.9+ from https://www.python.org/downloads/ if needed. Extract the ZIP, open the folder and double-click `START-HERE.cmd`. Paste the path of a project folder or its .uproject file. The project can be closed during a static audit.

Alternatively, open a terminal in this folder:

```powershell
py -3 aegon.py audit "C:\Games\MyProject\MyProject.uproject"
py -3 aegon.py audit "C:\Games\MyProject" --output audit-report.json
py -3 aegon.py fps examples/frame_times.csv
py -3 -m unittest discover -s tests -v
```

On Linux/macOS substitute `python3` for `py -3`. Reports are only written when `--output` is supplied, and existing output files are never overwritten.

### Frame-time input

Export or prepare a CSV with a header of `frame_ms` followed by one positive elapsed time in milliseconds per frame. A differently named column can be selected with `--column`. Example:

```csv
frame_ms
16.7
18.2
33.3
```

The tool calculates throughput FPS as 1000 divided by mean frame duration. Percentiles are linearly interpolated. Invalid rows are skipped and counted. It does not capture live FPS or parse arbitrary Unreal Insights trace formats.

## Limitations and privacy

This is a static, read-only diagnostic helper, not an Unreal renderer or a visual material inspector. It cannot determine actual GPU shader-model support, effective inherited rendering settings, VRAM use, asset quality, or scene performance from files alone. It does not modify settings, open Unreal, validate binary assets or repair builds. Log matches are heuristic, not confirmed errors, and cover only the tails of up to five recent logs. No log line contents are copied into reports. Reports contain hardware details, project/asset names and config values; review them before sharing. Test fixtures use synthetic files, not real Unreal assets.

## Contributing

Use Issues to report reproducible bugs or suggest improvements. Include OS, Python version, Unreal version and sanitized reproduction steps. See CONTRIBUTING.md. Planned improvements include Editor-side profiling integration and deeper asset validation; these are not implemented in this release.

## License

MIT. See LICENSE.
