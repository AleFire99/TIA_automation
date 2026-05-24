"""
plant.json → PlantModel dataclasses + bridge to list[Row].

load_plant_json(path)          → validated dict
plant_model_to_rows(plant)     → list[Row]  (primary bridge for existing pipeline)
rows_to_plant_model(rows, ...) → dict       (migration helper: xlsx → plant.json)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pipeline.parse import Row

_SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schemas" / "plant.json"


# ---------------------------------------------------------------------------
# Dataclasses (mirror the JSON Schema v1.1.0)
# ---------------------------------------------------------------------------

@dataclass
class Signal:
    tag_name: str
    io_type: str        # DI / DO / AI / AO
    data_type: str      # BOOL / INT / DINT / REAL / WORD
    device_type: str    # ZSL, ZSH, XY, WT, ...
    device_n: str       # 01, 01A, 01B, ""
    comment: str | None


@dataclass
class ChildDevice:
    tag: str
    description: str | None
    udt: str | None
    signals: list[Signal]


@dataclass
class Device:
    tag: str
    description: str | None
    udt: str | None
    signals: list[Signal]
    child_devices: list[ChildDevice] = field(default_factory=list)


@dataclass
class Area:
    name: str
    description: str | None
    devices: list[Device]


@dataclass
class PlantModel:
    schema_version: str
    source: dict[str, Any]
    project_name: str
    description: str | None
    revision: str | None
    customer: str | None
    areas: list[Area]


# ---------------------------------------------------------------------------
# Load + validate
# ---------------------------------------------------------------------------

def load_plant_json(path: Path) -> dict:
    """Load and JSON-Schema-validate a plant.json file. Returns raw dict."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    try:
        import jsonschema  # optional dep — skip validation if not installed
        with open(_SCHEMA_PATH, encoding="utf-8") as f:
            schema = json.load(f)
        validator = jsonschema.Draft202012Validator(schema)
        errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
        if errors:
            msgs = [f"  {'.'.join(str(p) for p in e.path) or '<root>'}: {e.message}" for e in errors[:5]]
            raise ValueError(f"plant.json schema validation failed:\n" + "\n".join(msgs))
    except ImportError:
        pass  # jsonschema not installed — skip validation silently

    return data


def parse_plant_model(data: dict) -> PlantModel:
    """Parse a validated plant.json dict into a PlantModel."""
    proj = data["project"]
    areas = [_parse_area(a) for a in proj.get("areas", [])]
    return PlantModel(
        schema_version=data["schema_version"],
        source=data["source"],
        project_name=proj["name"],
        description=proj.get("description"),
        revision=proj.get("revision"),
        customer=proj.get("customer"),
        areas=areas,
    )


def _parse_area(a: dict) -> Area:
    return Area(
        name=a["name"],
        description=a.get("description"),
        devices=[_parse_device(d) for d in a.get("devices", [])],
    )


def _parse_device(d: dict) -> Device:
    return Device(
        tag=d["tag"],
        description=d.get("description"),
        udt=d.get("udt"),
        signals=[_parse_signal(s) for s in d.get("signals", [])],
        child_devices=[_parse_child(c) for c in d.get("child_devices", [])],
    )


def _parse_child(c: dict) -> ChildDevice:
    return ChildDevice(
        tag=c["tag"],
        description=c.get("description"),
        udt=c.get("udt"),
        signals=[_parse_signal(s) for s in c.get("signals", [])],
    )


def _parse_signal(s: dict) -> Signal:
    return Signal(
        tag_name=s["tag_name"],
        io_type=s["io_type"].upper(),
        data_type=s["data_type"].upper(),
        device_type=s["device_type"],
        device_n=s.get("device_n", ""),
        comment=s.get("comment"),
    )


# ---------------------------------------------------------------------------
# Bridge: plant.json dict → list[Row]  (feeds existing pipeline unchanged)
# ---------------------------------------------------------------------------

def plant_model_to_rows(plant: dict) -> list[Row]:
    """
    Convert a plant.json dict to list[Row] for use with existing
    resolve.py / generate.py / generate_tag_tables.py.

    Traversal: areas → devices → signals (+ child devices).
    cpu, tag_table, address are left empty — filled from IO list assignment.
    """
    rows: list[Row] = []
    for area in plant["project"].get("areas", []):
        area_name = area["name"]
        for dev in area.get("devices", []):
            _append_device_rows(rows, area_name, dev["tag"], dev.get("udt"), dev.get("signals", []))
            for child in dev.get("child_devices", []):
                instance = dev["tag"] + "." + child["tag"]
                _append_device_rows(rows, area_name, instance, child.get("udt"), child.get("signals", []))
    return rows


def _append_device_rows(
    rows: list[Row],
    area: str,
    instance: str,
    udt_override: str | None,
    signals: list[dict],
) -> None:
    for s in signals:
        rows.append(Row(
            cpu="",           # assigned in IO list phase
            area=area,
            device_type=s["device_type"],
            device_n=s.get("device_n", ""),
            instance=instance,
            udt_override=udt_override,
            tag_name=s["tag_name"],
            tag_table="",     # assigned in IO list phase
            io_type=s["io_type"].upper(),
            data_type=s["data_type"].upper(),
            address="",       # assigned in IO list phase
            comment=s.get("comment") or "",
        ))


# ---------------------------------------------------------------------------
# Bridge: list[Row] → plant.json dict  (migration helper)
# ---------------------------------------------------------------------------

def rows_to_plant_model(
    rows: list[Row],
    project_name: str,
    source_meta: dict | None = None,
) -> dict:
    """
    Convert a list[Row] (from xlsx/csv) into a plant.json dict.
    Groups rows by (area, top_device). UDT overrides are propagated.
    Useful for migrating existing IO lists to plant.json format.
    Note: cpu, tag_table, address are NOT stored in plant.json (v1.1.0).
    """
    if source_meta is None:
        source_meta = {"tool": "rows_to_plant_model", "tool_version": "0.0.0", "exported_at": _now_iso(), "plant3d_project": None, "notes": "Migrated from IO list"}

    # Group: area → top_device → {udt, children: {child_tag → {udt, sigs}}, sigs}
    areas_dict: dict[str, dict[str, dict]] = {}
    for row in rows:
        top, *rest = row.instance.split(".", 1) if row.instance else ("", [])
        child = rest[0] if rest else None

        area_d = areas_dict.setdefault(row.area, {})
        dev_d = area_d.setdefault(top, {"udt": None, "sigs": [], "children": {}})

        sig = {
            "tag_name": row.tag_name,
            "io_type": row.io_type,
            "data_type": row.data_type,
            "device_type": row.device_type,
            "device_n": row.device_n,
            "comment": row.comment or None,
        }

        if child:
            child_d = dev_d["children"].setdefault(child, {"udt": row.udt_override, "sigs": []})
            child_d["sigs"].append(sig)
        else:
            if row.udt_override:
                dev_d["udt"] = row.udt_override
            dev_d["sigs"].append(sig)

    areas_list = []
    for area_name, devices in areas_dict.items():
        devs_list = []
        for dev_tag, dev_data in devices.items():
            children = [
                {"tag": ct, "description": None, "udt": cd["udt"], "signals": cd["sigs"], "child_devices": []}
                for ct, cd in dev_data["children"].items()
            ]
            devs_list.append({
                "tag": dev_tag,
                "description": None,
                "udt": dev_data["udt"],
                "signals": dev_data["sigs"],
                "child_devices": children,
            })
        areas_list.append({"name": area_name, "description": None, "devices": devs_list})

    return {
        "schema_version": "1.1.0",
        "source": source_meta,
        "project": {
            "name": project_name,
            "description": None,
            "revision": None,
            "customer": None,
            "areas": areas_list,
        },
    }


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
