"""Plant JSON routes — upload and retrieve plant.json."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import JSONResponse

from app.state import session, DeviceEntry
from pipeline.plant_model import load_plant_json, plant_model_to_rows
from pipeline.resolve import load_manifest, load_udts, build_sig_lookup, detect_device_udts

router = APIRouter(tags=["plant"])


@router.post("/plant")
async def upload_plant(file: UploadFile = File(...)):
    """Upload a plant.json file. Parses, validates, resolves devices."""
    if not file.filename or not file.filename.endswith(".json"):
        raise HTTPException(400, "File must be a .json file")

    content = await file.read()

    # Write to temp file so load_plant_json can validate via schema
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)

    try:
        plant = load_plant_json(tmp_path)
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(422, f"Invalid plant.json: {exc}")
    finally:
        tmp_path.unlink(missing_ok=True)

    session.plant_path = None  # not persisted to disk in web upload
    session.plant_model = plant

    # Reset legacy xlsx path — plant.json is now primary
    session.xlsx_path = None

    # Auto-fill project name from plant.json
    project_name = plant.get("project", {}).get("name", "")
    if project_name and not session.config.project_name:
        session.config.project_name = project_name

    # Resolve devices from plant rows
    rows = plant_model_to_rows(plant)
    session.parsed_rows = rows

    # If AML already uploaded, apply hardware addresses/cpu/tag_table now
    if session.aml_stations and session.plc_device:
        from app.routes.files import _apply_aml_to_rows
        _apply_aml_to_rows(rows, session.aml_stations, session.plc_device)

    session.devices = _resolve_devices(rows, plant)

    return {
        "project_name": project_name,
        "area_count": len(plant.get("project", {}).get("areas", [])),
        "signal_count": len(rows),
        "device_count": len(session.devices),
        "devices": [_entry_to_dict(d) for d in session.devices],
    }


@router.get("/plant")
def get_plant():
    """Return currently loaded plant.json."""
    if session.plant_model is None:
        raise HTTPException(404, "No plant.json loaded")
    return session.plant_model


@router.delete("/plant")
def reset_plant():
    """Clear plant.json session state."""
    session.plant_model = None
    session.plant_path = None
    session.parsed_rows = []
    session.devices = []
    return {"ok": True}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _resolve_devices(rows, plant: dict) -> list[DeviceEntry]:
    try:
        from pipeline.manifest_client import fetch_manifest_from_config
        manifest = fetch_manifest_from_config()
        udts = load_udts(manifest)
        sig_lookup = build_sig_lookup(udts)
        top_udt_map = detect_device_udts(rows, udts, sig_lookup)
    except Exception:
        top_udt_map = {}

    # Build description lookup: (area_name, device_tag) → description
    desc_lookup: dict[tuple[str, str], str] = {}
    for area in plant.get("project", {}).get("areas", []):
        area_name = area.get("name", "") or ""
        for dev in area.get("devices", []):
            tag = dev.get("tag", "")
            desc_lookup[(area_name, tag)] = dev.get("description") or ""
            for child in dev.get("child_devices", []):
                child_tag = child.get("tag", "")
                desc_lookup[(area_name, child_tag)] = child.get("description") or ""

    seen: dict[tuple, int] = {}
    entries: list[DeviceEntry] = []
    idx = 0

    for row in rows:
        top = row.instance.split(".")[0] if row.instance else ""
        key = (row.cpu, row.area, top)
        if key in seen:
            continue
        seen[key] = idx
        udt = row.udt_override or top_udt_map.get(key, "")
        sig_count = sum(1 for r in rows if r.cpu == row.cpu and r.area == row.area
                        and (r.instance.split(".")[0] if r.instance else "") == top)
        path = f"{row.area}.{top}" if row.area else top
        status = "Resolved" if udt else "Unresolved"
        description = desc_lookup.get((row.area or "", top), "")
        entries.append(DeviceEntry(idx=idx, path=path, tag=top, area=row.area or "",
                                   udt=udt, sigs=sig_count, status=status, description=description))
        idx += 1

    return entries


def _entry_to_dict(d: DeviceEntry) -> dict:
    return {"idx": d.idx, "path": d.path, "tag": d.tag, "area": d.area,
            "udt": d.udt, "sigs": d.sigs, "status": d.status, "description": d.description}
