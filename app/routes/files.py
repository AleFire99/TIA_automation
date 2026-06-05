"""File upload routes — xlsx IO list + AML hardware config."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from pipeline.parse import read_io_list
from pipeline.resolve import (
    load_udts,
    build_sig_lookup,
    detect_device_udts,
)
from app.state import session, DeviceEntry as StateDevice
from app.aml_parser import parse_aml, compute_aml_addresses

router = APIRouter(tags=["files"])

# Temp dir persists for process lifetime
_UPLOAD_DIR = Path(tempfile.mkdtemp(prefix="nte_configurator_"))


@router.post("/upload/xlsx")
async def upload_xlsx(file: UploadFile):
    if not file.filename.endswith((".xlsx", ".xls", ".csv")):
        raise HTTPException(400, "Expected .xlsx or .csv file")

    dest = _UPLOAD_DIR / file.filename
    dest.write_bytes(await file.read())
    session.xlsx_path = dest

    try:
        rows = read_io_list(dest)
    except Exception as e:
        raise HTTPException(422, str(e))

    session.parsed_rows = rows
    session.devices = _resolve_devices(rows)
    # Derive project name from filename
    if not session.config.project_name:
        session.config.project_name = dest.stem

    row_dicts = [
        {
            "cpu": r.cpu,
            "io_type": r.io_type,
            "address": r.address,
            "tag_name": r.tag_name,
            "tag_table": r.tag_table,
            "instance": r.instance,
            "comment": r.comment,
        }
        for r in rows
    ]

    raw_count = sum(1 for r in rows if not r.instance)
    return {
        "filename": file.filename,
        "rows": row_dicts,
        "total": len(rows),
        "raw_signals": raw_count,
        "devices": len(session.devices),
        "project_name": session.config.project_name,
    }


@router.post("/upload/aml")
async def upload_aml(file: UploadFile):
    if not file.filename.endswith(".aml"):
        raise HTTPException(400, "Expected .aml file")

    dest = _UPLOAD_DIR / file.filename
    dest.write_bytes(await file.read())
    session.aml_path = dest

    try:
        hw = parse_aml(dest)
    except Exception as e:
        raise HTTPException(422, f"Failed to parse AML: {e}")

    plc_name = hw["plc_device"]
    session.plc_device = plc_name
    session.aml_stations = hw.get("stations", [])

    # Apply AML data to rows if already loaded (plant.json or xlsx path)
    addresses_assigned = 0
    devices = []
    if session.parsed_rows:
        addresses_assigned = _apply_aml_to_rows(
            session.parsed_rows, hw["stations"], plc_name
        )
        devices = _resolve_devices(session.parsed_rows)
        session.devices = devices

    return {
        "filename": file.filename,
        "plc_device": plc_name,
        "stations": hw["stations"],
        "grand_totals": hw["grand_totals"],
        "addresses_assigned": addresses_assigned,
        "devices": [_device_to_dict(d) for d in devices],
    }


@router.delete("/upload")
async def reset_uploads():
    """Clear uploaded files and session state."""
    session.xlsx_path = None
    session.aml_path = None
    session.plc_device = None
    session.parsed_rows = []
    session.devices = []
    session.config.project_name = ""
    return {"ok": True}


# ── helpers ──────────────────────────────────────────────────────────────────

_TAG_TABLE_NAMES = {
    "DI": "DigitalInputs",
    "DO": "DigitalOutputs",
    "AI": "AnalogInputs",
    "AO": "AnalogOutputs",
}


def _apply_aml_to_rows(rows, stations: list[dict], plc_name: str) -> int:
    """Fill empty cpu / tag_table / address fields on rows from AML data.

    Only touches fields that are currently empty — does not overwrite
    engineer-assigned values. Returns count of addresses assigned.
    """
    addr_pool = compute_aml_addresses(stations)
    pool_idx = {"DI": 0, "DO": 0, "AI": 0, "AO": 0}
    addr_count = 0

    for row in rows:
        if not row.cpu:
            row.cpu = plc_name
        if not row.tag_table:
            row.tag_table = _TAG_TABLE_NAMES.get(row.io_type, row.io_type)
        if not row.address:
            io = row.io_type
            idx = pool_idx.get(io, 0)
            if idx < len(addr_pool.get(io, [])):
                row.address = addr_pool[io][idx]
                pool_idx[io] = idx + 1
                addr_count += 1

    return addr_count


def _resolve_devices(rows) -> list[StateDevice]:
    """Run resolve_devices pipeline on parsed rows."""
    try:
        udts = load_udts()
        sig_lookup = build_sig_lookup(udts)
        top_udt_map = detect_device_udts(rows, udts, sig_lookup)
    except SystemExit:
        # manifest not found — return empty, frontend shows warning
        return []

    seen: dict[tuple, StateDevice] = {}
    idx = 0
    for r in rows:
        if not r.instance:
            continue
        top_dev = r.instance.split(".")[0]
        key = (r.cpu, r.area, top_dev)
        if key in seen:
            seen[key].sigs += 0  # count already incremented below
            continue
        udt = top_udt_map.get(key, "")
        path = f"{r.area}.{top_dev}" if r.area else top_dev
        sigs = sum(
            1 for rx in rows
            if rx.instance and rx.instance.split(".")[0] == top_dev and rx.cpu == r.cpu
        )
        status = "Resolved" if udt else "Unresolved"
        entry = StateDevice(idx=idx, path=path, tag=top_dev, area=r.area, udt=udt, sigs=sigs, status=status)
        seen[key] = entry
        idx += 1

    return list(seen.values())


def _device_to_dict(d: StateDevice) -> dict:
    return {
        "idx": d.idx,
        "path": d.path,
        "tag": d.tag,
        "udt": d.udt,
        "sigs": d.sigs,
        "status": d.status,
    }
