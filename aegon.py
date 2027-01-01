#!/usr/bin/env python3
"""Read-only Unreal project diagnostics. Python 3.9+, standard library only."""
import argparse
import csv
import json
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
from collections import Counter
from pathlib import Path

VERSION = "0.1.0"
MIB = 1024 ** 2
LOG_RULES = {
    "shader": r"shader.*(?:error|failed|unsupported)|shader model.*not supported|\bSM6\b.*(?:unsupported|not supported)",
    "memory": r"out of (?:video )?memory|out of memory|D3D device.*removed|DXGI_ERROR_DEVICE_(?:REMOVED|HUNG)",
    "asset": r"failed to load|can't find file|failed to find object|missing package",
    "build": r"error C\d{4}|OtherCompilationError|build returned [1-9]\d*|fatal error",
    "crash": r"fatal error|unhandled exception|assertion failed|ensure condition failed",
}
RENDER_KEYS = {
    "r.DynamicGlobalIlluminationMethod", "r.ReflectionMethod",
    "r.Shadow.Virtual.Enable", "r.Nanite.ProjectEnabled",
    "r.RayTracing", "r.AntiAliasingMethod", "r.ScreenPercentage",
    "r.DefaultFeature.AutoExposure", "DefaultGraphicsRHI",
    "D3D12TargetedShaderFormats", "D3D11TargetedShaderFormats",
}
def root_for(path):
    p = Path(path).expanduser().resolve()
    if p.is_file() and p.suffix.lower() == ".uproject":
        return p.parent, p
    if not p.is_dir():
        raise ValueError("Provide a project folder or .uproject file.")
    files = sorted(p.glob("*.uproject"))
    if len(files) != 1:
        raise ValueError("Expected one .uproject in this folder; specify the file directly.")
    return p, files[0]

def walk_files(folder):
    if not folder.is_dir() or folder.is_symlink():
        return
    for base, dirs, files in os.walk(folder, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not Path(base, d).is_symlink())
        for name in sorted(files):
            p = Path(base, name)
            if not p.is_symlink() and p.is_file():
                yield p

def read_config(root):
    found = []
    keys = {k.lower() for k in RENDER_KEYS}
    for p in walk_files(root / "Config"):
        if p.suffix.lower() != ".ini":
            continue
        section = ""
        for n, line in enumerate(p.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
            line = line.strip()
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1]
            if line.startswith((";", "#")) or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip().lstrip("+-!.")
            if key.lower() in keys:
                found.append({"file": p.relative_to(root).as_posix(), "line": n,
                              "section": section, "key": key, "value": value.strip()})
    return found

def inventory(root):
    count = Counter()
    sizes = Counter()
    largest = []
    for p in walk_files(root / "Content"):
        if p.suffix.lower() not in {".uasset", ".umap", ".ubulk", ".uexp", ".uptnl"}:
            continue
        try:
            size = p.stat().st_size
        except OSError:
            continue
        ext = p.suffix.lower()
        count[ext] += 1
        sizes[ext] += size
        largest.append((size, p.relative_to(root).as_posix()))
    largest.sort(key=lambda x: (-x[0], x[1]))
    return {"count": sum(count.values()), "total_mib": round(sum(sizes.values()) / MIB, 2),
            "by_extension": {k: {"files": count[k], "mib": round(sizes[k] / MIB, 2)} for k in sorted(count)},
            "largest": [{"path": p, "mib": round(s / MIB, 2)} for s, p in largest[:20]]}

def scan_logs(root):
    folder = root / "Saved" / "Logs"
    files = sorted((p for p in walk_files(folder) if p.suffix.lower() == ".log"),
                   key=lambda p: p.stat().st_mtime, reverse=True)[:5]
    counts = Counter()
    examples = {key: [] for key in LOG_RULES}
    for p in files:
        # Read the tail only; avoids allocating very large logs.
        with p.open("rb") as f:
            f.seek(max(0, p.stat().st_size - 4 * MIB))
            data = f.read().decode("utf-8", errors="replace")
        for line in data.splitlines():
            for category, pattern in LOG_RULES.items():
                if re.search(pattern, line, re.I):
                    counts[category] += 1
                    if len(examples[category]) < 3:
                        examples[category].append(p.name)
    return {"files_scanned": [p.name for p in files],
            "matches": dict(counts), "example_log_names": {k:v for k,v in examples.items() if v},
            "scope": "Up to five newest logs, last 4 MiB each; counts are matching lines, not unique failures."}

def hardware(folder):
    usage = shutil.disk_usage(folder)
    result = {"os": platform.system(), "release": platform.release(),
              "logical_cpus": os.cpu_count(), "architecture": platform.machine(),
              "free_disk_gib": round(usage.free / 1024**3, 2)}
    if platform.system() == "Windows":
        ps = "Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion,AdapterRAM | ConvertTo-Json -Compress"
        try:
            run = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps],
                                 capture_output=True, text=True, timeout=15, check=True)
            result["gpu"] = json.loads(run.stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            result["gpu_note"] = "GPU query unavailable. Check dxdiag manually."
    result["note"] = "GPU name/driver do not establish shader-model support; verify with Unreal logs and dxdiag."
    return result

def audit(path):
    root, descriptor = root_for(path)
    data = json.loads(descriptor.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Invalid .uproject JSON: expected an object.")
    config = read_config(root)
    assets = inventory(root)
    logs = scan_logs(root)
    advice = []
    for entry in config:
        key, val = entry["key"].lower(), entry["value"].lower()
        if (key == "r.raytracing" and val in {"1", "true"}) or "sm6" in val:
            advice.append("Advanced rendering setting observed: " + entry["key"] + ". Verify actual GPU/RHI support before changing it.")
    if logs["matches"].get("shader"):
        advice.append("Shader-related log matches found. Inspect the newest log for the first real error; verify RHI and shader support.")
    if logs["matches"].get("memory"):
        advice.append("Memory/device error indicators found. Profile GPU memory, texture streaming and driver stability.")
    if assets["largest"] and assets["largest"][0]["mib"] >= 100:
        advice.append("Large asset files detected. Inspect their type and streaming/LOD settings in the Editor; size alone is not a defect.")
    if not logs["files_scanned"]:
        advice.append("No saved logs found. Run the Unreal project to generate diagnostic evidence.")
    return {"tool_version": VERSION, "project": descriptor.stem,
            "engine_association": data.get("EngineAssociation", "not specified"),
            "enabled_plugins": [x.get("Name") for x in data.get("Plugins", []) if isinstance(x, dict) and x.get("Enabled")],
            "hardware": hardware(root), "render_settings": config, "asset_inventory": assets,
            "logs": logs, "recommendations": list(dict.fromkeys(advice)),
            "limitations": "Static audit only. No assets, configs or logs modified. Config entries are not resolved effective engine settings."}

def percentile(values, q):
    ordered = sorted(values)
    index = (len(ordered) - 1) * q
    lo, hi = math.floor(index), math.ceil(index)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (index - lo)

def analyze_csv(path, column="frame_ms"):
    values = []
    skipped = 0
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if column not in (reader.fieldnames or []):
            raise ValueError("CSV missing column: " + column)
        for row in reader:
            try:
                val = float(row[column])
                if not math.isfinite(val) or val <= 0:
                    raise ValueError()
                values.append(val)
            except (ValueError, TypeError):
                skipped += 1
    if not values:
        raise ValueError("No valid positive frame times in milliseconds.")
    mean = statistics.mean(values)
    return {"samples": len(values), "skipped": skipped, "average_fps": round(1000 / mean, 2),
            "mean_ms": round(mean, 3), "median_ms": round(statistics.median(values), 3),
            "p95_ms": round(percentile(values, .95), 3), "p99_ms": round(percentile(values, .99), 3),
            "worst_ms": round(max(values), 3),
            "frames_over_33_33_ms_percent": round(100 * sum(v > 1000 / 30 for v in values) / len(values), 2),
            "frames_over_16_67_ms_percent": round(100 * sum(v > 1000 / 60 for v in values) / len(values), 2),
            "note": "Each row must represent one frame in milliseconds. This does not capture FPS itself."}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    sub = parser.add_subparsers(dest="command", required=True)
    project = sub.add_parser("audit", help="Inspect an Unreal project without modifying it")
    project.add_argument("project")
    fps = sub.add_parser("fps", help="Analyze a frame-time CSV")
    fps.add_argument("csv")
    fps.add_argument("--column", default="frame_ms")
    for command in (project, fps):
        command.add_argument("--output", help="Optional new JSON report path (will not overwrite)")
    args = parser.parse_args(argv)
    try:
        report = audit(args.project) if args.command == "audit" else analyze_csv(args.csv, args.column)
        output = json.dumps(report, indent=2, ensure_ascii=True)
        if args.output:
            with Path(args.output).open("x", encoding="utf-8") as f:
                f.write(output + "\n")
        print(output)
        return 0
    except (OSError, ValueError, TypeError) as exc:
        print(f"Aegon: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
