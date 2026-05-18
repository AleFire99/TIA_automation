"""
Resolve device instances -> UDT names and FB info from dist/library_manifest.json.

Public API:
    load_manifest()      -> raw manifest dict
    load_udts()          -> dict[udt_name, UdtInfo]
    load_fbs()           -> (ctrl_fbs, sim_fbs) both dict[udt_name, FbInfo]
    build_sig_lookup()   -> dict[frozenset[field_names], udt_name]
    detect_device_udts() -> dict[(cpu, area, device), udt_name]
    build_plant_path()   -> "Plant".Area.Dev[.DEVICES.field[.out]] or None
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

import config as cfg
from pipeline.parse import Row


@dataclass
class UdtInfo:
    name: str
    devices: dict[str, str]   # field_name -> child type_name
    has_out: bool
    cmd_ack: bool = False          # UDT has CMD.ack field
    cmd_manual_mode: bool = False  # UDT has CMD.manual_mode field


@dataclass
class FbInfo:
    name: str         # TIA block name
    udt_type: str     # corresponding UDT
    param_name: str   # VAR_IN_OUT parameter name
    is_sim: bool


def load_manifest() -> dict:
    if not cfg.MANIFEST_PATH.exists():
        sys.exit(
            f"Library manifest not found: {cfg.MANIFEST_PATH}\n"
            "Run wiki/scripts/generate_docs.py first."
        )
    return json.loads(cfg.MANIFEST_PATH.read_text(encoding="utf-8"))


def _parse_cmd_fields(udt_name: str) -> tuple[bool, bool]:
    """Return (cmd_ack, cmd_manual_mode) by scanning the .udt source file."""
    matches = list(cfg.UDT_SOURCES.rglob(f"{udt_name}.udt"))
    if not matches:
        return False, False
    text = matches[0].read_text(encoding="utf-8")
    cmd_block = re.search(r'CMD\s*:\s*Struct(.*?)END_STRUCT', text, re.DOTALL | re.IGNORECASE)
    if not cmd_block:
        return False, False
    body = cmd_block.group(1)
    return bool(re.search(r'\back\b', body)), bool(re.search(r'\bmanual_mode\b', body))


def load_udts() -> dict[str, UdtInfo]:
    data = load_manifest()
    result = {}
    for name, info in data["udts"].items():
        cmd_ack, cmd_manual_mode = _parse_cmd_fields(name)
        result[name] = UdtInfo(
            name=name,
            devices={k: v["type"] for k, v in info["devices"].items()},
            has_out=info["has_out"],
            cmd_ack=cmd_ack,
            cmd_manual_mode=cmd_manual_mode,
        )
    return result


def load_fbs() -> tuple[dict[str, FbInfo], dict[str, FbInfo]]:
    """Return (ctrl_fbs, sim_fbs) keyed by UDT type name."""
    data = load_manifest()
    ctrl: dict[str, FbInfo] = {}
    sim: dict[str, FbInfo] = {}
    for udt_type, entry in data["fbs"].items():
        if entry.get("ctrl"):
            ctrl[udt_type] = FbInfo(
                name=entry["ctrl"]["name"],
                udt_type=udt_type,
                param_name=entry["ctrl"]["param"],
                is_sim=False,
            )
        if entry.get("sim"):
            sim[udt_type] = FbInfo(
                name=entry["sim"]["name"],
                udt_type=udt_type,
                param_name=entry["sim"]["param"],
                is_sim=True,
            )
    return ctrl, sim


def build_sig_lookup(udts: dict[str, UdtInfo]) -> dict[frozenset, str]:
    """Map frozenset of DEVICES member names -> UDT name for auto-detection."""
    return {frozenset(u.devices): n for n, u in udts.items() if u.devices}


def _field_name(device_type: str, device_n: str) -> str:
    """Derive DEVICES member name from instrument code + tag number.

    XY + '01A' -> XYA  (DS valve open solenoid)
    XY + '01B' -> XYB  (DS valve close solenoid)
    ZSL + '01' -> ZSL  (no letter suffix)
    """
    suffix_m = re.search(r'[A-Za-z]+$', str(device_n))
    return device_type.upper() + (suffix_m.group(0).upper() if suffix_m else "")


def detect_device_udts(
    rows: list[Row],
    udts: dict[str, UdtInfo],
    sig_lookup: dict[frozenset, str],
) -> dict[tuple[str, str, str], str]:
    """Return {(cpu, area, top_device): udt_name} for every mapped device."""
    result: dict[tuple[str, str, str], str] = {}

    groups: dict[tuple[str, str, str], list[Row]] = {}
    for r in rows:
        if not r.instance:
            continue
        key = (r.cpu, r.area, r.instance.split(".")[0])
        groups.setdefault(key, []).append(r)

    for key, grp in groups.items():
        cpu, area, top_dev = key

        # Explicit colon override wins
        for r in grp:
            if r.udt_override and r.instance == top_dev:
                result[key] = r.udt_override
                break
        if key in result:
            continue

        # Collect direct field names and child device names for signature match
        direct = [r for r in grp if r.instance == top_dev]
        field_names = frozenset(_field_name(r.device_type, r.device_n) for r in direct)

        child_names: set[str] = set()
        for r in grp:
            parts = r.instance.split(".")
            if len(parts) >= 2 and parts[0] == top_dev:
                child_names.add(parts[1])

        sig = field_names if field_names else frozenset(child_names)
        if sig and sig in sig_lookup:
            result[key] = sig_lookup[sig]
        else:
            label = f"{area}.{top_dev}" if area else top_dev
            print(
                f"  [WARN] Cannot auto-detect UDT for [{cpu}] {label} "
                f"(candidates: {field_names or child_names}) "
                f"— use colon override e.g. '{top_dev}:UDT_Name'"
            )

    return result


def build_plant_path(
    row: Row,
    top_udt_map: dict[tuple[str, str, str], str],
    udts: dict[str, UdtInfo],
) -> str | None:
    """Resolve one IO row to its DB_Plant path.

    Returns None if the signal cannot be mapped (warning already printed).
    """
    parts = row.instance.split(".")
    top_dev = parts[0]
    prefix = f'"Plant".{row.area}.{top_dev}' if row.area else f'"Plant".{top_dev}'

    current_udt_name: str | None = top_udt_map.get((row.cpu, row.area, top_dev))

    for part in parts[1:]:
        prefix += f".DEVICES.{part}"
        if current_udt_name:
            parent = udts.get(current_udt_name)
            current_udt_name = parent.devices.get(part) if parent else None

    leaf_udt = udts.get(current_udt_name) if current_udt_name else None
    field = _field_name(row.device_type, row.device_n)
    is_output = row.io_type in ("DO", "AO")

    if leaf_udt is None:
        return f"{prefix}.DEVICES.{field}.out" if is_output else f"{prefix}.DEVICES.{field}"

    if leaf_udt.devices:
        if field not in leaf_udt.devices:
            print(
                f"  [WARN] '{field}' not in {current_udt_name}.DEVICES "
                f"(available: {sorted(leaf_udt.devices)}) — row: {row.tag_name}"
            )
            return None
        field_type = leaf_udt.devices[field]
        field_udt = udts.get(field_type)
        if is_output and field_udt and field_udt.has_out:
            return f"{prefix}.DEVICES.{field}.out"
        return f"{prefix}.DEVICES.{field}"

    if leaf_udt.has_out:
        return f"{prefix}.out" if is_output else None

    return f"{prefix}.DEVICES.{field}.out" if is_output else f"{prefix}.DEVICES.{field}"
