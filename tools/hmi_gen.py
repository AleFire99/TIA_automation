"""
plant.json + library manifest → project.json for tia-hmi

CLI:
    uv run python tools/hmi_gen.py --plant plant.json --output hmi/project.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from pipeline.plant_model import load_plant_json, parse_plant_model, plant_model_to_rows, PlantModel
from pipeline.resolve import (
    build_sig_lookup,
    build_plant_path,
    detect_device_udts,
    load_udts,
    _field_name,
)


def _device_descriptions(model: PlantModel) -> dict[tuple[str, str], str | None]:
    """Map (area_name, device_tag) → description for all top-level devices."""
    result: dict[tuple[str, str], str | None] = {}
    for area in model.areas:
        for dev in area.devices:
            result[(area.name, dev.tag)] = dev.description
    return result


def generate_hmi_config(plant_path: Path) -> dict:
    """Return project.json dict for tia-hmi from plant.json."""
    data = load_plant_json(plant_path)
    model = parse_plant_model(data)
    rows = plant_model_to_rows(data)

    udts = load_udts()
    sig_lookup = build_sig_lookup(udts)
    top_udt_map = detect_device_udts(rows, udts, sig_lookup)

    # Devices with no direct signals (e.g. UDT_Nolvac) produce no rows for
    # detect_device_udts, so their explicit plant.json UDT hint is missed.
    for area in model.areas:
        for dev in area.devices:
            if dev.udt:
                key = ("", area.name, dev.tag)
                if key not in top_udt_map:
                    top_udt_map[key] = dev.udt

    descs = _device_descriptions(model)

    # Preserve plant.json device order
    seen: list[tuple[str, str]] = []
    for row in rows:
        key = (row.area, row.instance.split(".")[0])
        if key not in seen:
            seen.append(key)

    devices_out = []
    for area, top_dev in seen:
        udt = top_udt_map.get(("", area, top_dev))
        path = f"{area}.{top_dev}" if area else top_dev
        description = descs.get((area, top_dev))

        device_rows = [
            r for r in rows
            if r.area == area and r.instance.split(".")[0] == top_dev
        ]

        signals_out = []
        for row in device_rows:
            plc_var = build_plant_path(row, top_udt_map, udts)
            if plc_var is None:
                continue
            signals_out.append({
                "field": _field_name(row.device_type, row.device_n),
                "io_type": row.io_type,
                "data_type": row.data_type,
                "plc_var": plc_var,
                "comment": row.comment or None,
            })

        devices_out.append({
            "tag": top_dev,
            "path": path,
            "area": area,
            "udt": udt,
            "description": description,
            "signals": signals_out,
        })

    return {
        "project": model.project_name,
        "plc_base_url": "",
        "devices": devices_out,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate HMI project.json from plant.json + library manifest"
    )
    parser.add_argument("--plant", required=True, help="Path to plant.json")
    parser.add_argument("--output", required=True, help="Output path for project.json")
    args = parser.parse_args()

    plant_path = Path(args.plant)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    config = generate_hmi_config(plant_path)
    output_path.write_text(
        json.dumps(config, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Written: {output_path}  ({len(config['devices'])} devices)")


if __name__ == "__main__":
    main()
