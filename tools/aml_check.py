"""
AML hardware check: cross-validate IO list against hardware config (.aml).

Checks per-CPU:
  1. CPU in IO list -> match against AML station by name (case-insensitive)
  2. Per-IO-type capacity check: used <= available
  3. CPU in IO list but missing in AML -> ERROR
  4. AML station not referenced in IO list -> WARNING
  5. Signals with no CPU assigned -> WARNING

CLI:    uv run python tools/aml_check.py --io-list io_list.xlsx --aml hardware.aml [--json]

Exit code: 0 = all OK, 1 = warnings only, 2 = errors found.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.aml_parser import parse_aml


@dataclass
class CheckResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    info: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "errors": self.errors,
            "warnings": self.warnings,
            "info": self.info,
        }

    def print_report(self) -> None:
        status = "OK" if self.ok else "FAILED"
        print(f"\n=== AML Hardware Check: {status} ===\n")
        for msg in self.info:
            print(f"  [INFO]    {msg}")
        for msg in self.warnings:
            print(f"  [WARNING] {msg}")
        for msg in self.errors:
            print(f"  [ERROR]   {msg}")
        print()


def check_io_list(rows, aml_data: dict) -> CheckResult:
    """Cross-validate IO list rows against AML hardware config.

    rows: list[Row] with r.cpu and r.io_type filled
    aml_data: parsed dict from parse_aml()
    """
    result = CheckResult()

    # Build per-CPU IO counts
    cpu_counts: dict[str, dict[str, int]] = {}
    unassigned = 0
    for r in rows:
        cpu = r.cpu.strip() if r.cpu else ""
        if not cpu:
            unassigned += 1
            continue
        if cpu not in cpu_counts:
            cpu_counts[cpu] = {"di": 0, "do": 0, "ai": 0, "ao": 0}
        key = r.io_type.lower()
        if key in cpu_counts[cpu]:
            cpu_counts[cpu][key] += 1

    if unassigned:
        result.warnings.append(
            f"{unassigned} signal{'s' if unassigned != 1 else ''} have no CPU assigned — skipped"
        )

    # Build AML station lookup: lower(name) -> {display, totals}
    stations = aml_data.get("stations", [])
    aml_lookup: dict[str, dict] = {}
    for station in stations:
        cpu_info = station.get("cpu") or {}
        name = (cpu_info.get("name") or station.get("name", "")).strip()
        if name:
            aml_lookup[name.lower()] = {
                "display": name,
                "totals": station.get("totals", {}),
            }

    if not stations:
        result.warnings.append("No PLC stations found in AML — check file format")

    # Grand totals summary
    total_io = {k: sum(c[k] for c in cpu_counts.values()) for k in ("di", "do", "ai", "ao")}
    aml_grand = aml_data.get("grand_totals", {})
    result.info.append(
        f"IO list signals: DI={total_io['di']} DO={total_io['do']} "
        f"AI={total_io['ai']} AO={total_io['ao']}"
    )
    result.info.append(
        f"AML total capacity ({len(stations)} station{'s' if len(stations) != 1 else ''}): "
        f"DI={aml_grand.get('di', 0)} DO={aml_grand.get('do', 0)} "
        f"AI={aml_grand.get('ai', 0)} AO={aml_grand.get('ao', 0)}"
    )

    # Per-CPU check
    matched_stations: set[str] = set()
    for cpu_name, counts in sorted(cpu_counts.items()):
        station = aml_lookup.get(cpu_name.lower())
        if station is None:
            avail = [v["display"] for v in aml_lookup.values()]
            result.errors.append(
                f"CPU '{cpu_name}' in IO list not found in AML"
                + (f" (available: {avail})" if avail else " (no stations in AML)")
            )
            continue
        matched_stations.add(cpu_name.lower())
        cap = station["totals"]
        result.info.append(f"CPU '{cpu_name}':")
        for io_key, label in [("di", "DI"), ("do", "DO"), ("ai", "AI"), ("ao", "AO")]:
            used = counts[io_key]
            avail = cap.get(io_key, 0)
            if used == 0 and avail == 0:
                continue
            if used > avail:
                result.errors.append(
                    f"  {label}: {used} signals exceeds capacity {avail} on '{cpu_name}'"
                )
            elif used == avail:
                result.info.append(f"  {label}: {used}/{avail} — fully used")
            else:
                result.info.append(f"  {label}: {used}/{avail} — {avail - used} spare")

    # Unused AML stations
    for key, station in aml_lookup.items():
        if key not in matched_stations:
            result.warnings.append(
                f"AML station '{station['display']}' not referenced in IO list"
            )

    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Cross-validate IO list against AML hardware config")
    parser.add_argument("--io-list", required=True, dest="io_list",
                        help="Path to IO list .xlsx or .csv")
    parser.add_argument("--aml", required=True, help="Path to .aml hardware config")
    parser.add_argument("--json", action="store_true",
                        help="Output JSON report instead of human-readable text")
    args = parser.parse_args()

    io_list_path = Path(args.io_list)
    aml_path = Path(args.aml)

    for p, label in [(io_list_path, "IO list"), (aml_path, "AML file")]:
        if not p.exists():
            sys.exit(f"{label} not found: {p}")

    from pipeline.parse import read_io_list
    rows = read_io_list(io_list_path)
    aml = parse_aml(aml_path)
    result = check_io_list(rows, aml)

    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        result.print_report()

    if result.errors:
        sys.exit(2)
    elif result.warnings:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
