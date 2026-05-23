"""
AML sanity check: cross-validate plant.json against hardware config (.aml).

Checks:
  1. Total signal counts (DI/DO/AI/AO) in plant.json vs AML total capacity
  2. Reports per-station breakdown from AML for engineering reference

CPU assignment is not in plant.json (it lives in the IO list). This check
validates overall hardware capacity, not per-CPU distribution.

CLI:
    uv run python tools/aml_check.py --plant plant.json --aml hardware.aml [--json]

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
from pipeline.plant_model import load_plant_json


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
        print(f"\n=== AML Sanity Check: {status} ===\n")
        for msg in self.info:
            print(f"  [INFO]    {msg}")
        for msg in self.warnings:
            print(f"  [WARNING] {msg}")
        for msg in self.errors:
            print(f"  [ERROR]   {msg}")
        print()


def check(plant_path: Path, aml_path: Path) -> CheckResult:
    result = CheckResult()

    plant = load_plant_json(plant_path)
    aml = parse_aml(aml_path)

    aml_stations = aml.get("stations", [])
    aml_grand = aml.get("grand_totals", {"di": 0, "do": 0, "ai": 0, "ao": 0})

    # Plant signal totals (global — CPU assignment is in IO list, not plant.json)
    plant_counts = _count_io_global(plant)

    result.info.append(
        f"plant.json signals: "
        f"DI={plant_counts['di']} DO={plant_counts['do']} "
        f"AI={plant_counts['ai']} AO={plant_counts['ao']}"
    )
    result.info.append(
        f"AML total capacity ({len(aml_stations)} station{'s' if len(aml_stations) != 1 else ''}): "
        f"DI={aml_grand.get('di', 0)} DO={aml_grand.get('do', 0)} "
        f"AI={aml_grand.get('ai', 0)} AO={aml_grand.get('ao', 0)}"
    )

    # Per-station breakdown (informational)
    for station in aml_stations:
        cpu = station.get("cpu") or {}
        t = station.get("totals", {})
        result.info.append(
            f"  Station '{station.get('name', '?')}'"
            + (f" [{cpu.get('name', '')}]" if cpu.get("name") else "")
            + (f" {cpu.get('ip', '')}" if cpu.get("ip") else "")
            + f": DI={t.get('di', 0)} DO={t.get('do', 0)} AI={t.get('ai', 0)} AO={t.get('ao', 0)}"
        )

    # Capacity check: plant totals vs AML grand totals
    for io_key, label in [("di", "DI"), ("do", "DO"), ("ai", "AI"), ("ao", "AO")]:
        plant_n = plant_counts[io_key]
        aml_n = aml_grand.get(io_key, 0)
        if plant_n > aml_n:
            result.errors.append(
                f"{label}: plant.json has {plant_n} signals but AML total capacity is only {aml_n}"
            )
        elif plant_n == aml_n:
            result.info.append(f"{label}: {plant_n}/{aml_n} — fully used")
        else:
            spare = aml_n - plant_n
            result.info.append(f"{label}: {plant_n}/{aml_n} — {spare} spare channel{'s' if spare != 1 else ''}")

    if not aml_stations:
        result.warnings.append("No PLC stations found in AML — check file format")

    return result


def _count_io_global(plant: dict) -> dict[str, int]:
    """Count total DI/DO/AI/AO signals across all areas in plant.json."""
    counts = {"di": 0, "do": 0, "ai": 0, "ao": 0}
    for area in plant["project"].get("areas", []):
        for dev in area.get("devices", []):
            all_sigs = list(dev.get("signals", []))
            for child in dev.get("child_devices", []):
                all_sigs.extend(child.get("signals", []))
            for sig in all_sigs:
                key = sig.get("io_type", "").lower()
                if key in counts:
                    counts[key] += 1
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Cross-validate plant.json against AML hardware config")
    parser.add_argument("--plant", required=True, help="Path to plant.json")
    parser.add_argument("--aml", required=True, help="Path to .aml hardware config")
    parser.add_argument("--json", action="store_true", help="Output JSON report instead of human-readable text")
    args = parser.parse_args()

    plant_path = Path(args.plant)
    aml_path = Path(args.aml)

    for p, label in [(plant_path, "plant.json"), (aml_path, "AML file")]:
        if not p.exists():
            sys.exit(f"{label} not found: {p}")

    result = check(plant_path, aml_path)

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
