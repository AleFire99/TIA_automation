"""IO list routes — designer, assignments, and xlsx download."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from app.state import session

router = APIRouter(tags=["io-list"])


@router.get("/io-list/designer")
def io_list_designer():
    """Return all data needed by the IO List Designer screen."""
    if session.plant_model is None:
        raise HTTPException(400, "No plant.json loaded — upload via POST /api/plant first")

    rows = session.parsed_rows

    # Build device list: one entry per top-level device with IO counts + signal detail
    devices = []
    for entry in session.devices:
        area = entry.path.split(".")[0] if "." in entry.path else ""
        tag = entry.tag
        counts = {"di": 0, "do": 0, "ai": 0, "ao": 0}
        sigs = []
        for r in rows:
            r_top = r.instance.split(".")[0] if r.instance else ""
            if r_top == tag and r.area == area:
                key = r.io_type.lower()
                if key in counts:
                    counts[key] += 1
                sigs.append({
                    "tag_name": r.tag_name,
                    "io_type": r.io_type,
                    "device_type": r.device_type,
                    "device_n": r.device_n,
                })
        devices.append({
            "path": entry.path,
            "tag": tag,
            "area": area,
            "udt": entry.udt,
            "status": entry.status,
            **counts,
            "signals": sigs,
        })

    # CPU list from AML stations
    cpus = []
    for station in (session.aml_stations or []):
        cpu = station.get("cpu") or {}
        t = station.get("totals", {})
        cpus.append({
            "name": cpu.get("name", station.get("name", "")),
            "model": cpu.get("type_name", ""),
            "ip": cpu.get("ip", ""),
            "totals": {k: t.get(k, 0) for k in ("di", "do", "ai", "ao")},
        })

    return {
        "devices": devices,
        "cpus": cpus,
        "assignments": session.io_assignments,
        "jb_config": session.jb_config,
    }


@router.post("/io-list/assignments")
async def save_assignments(request: Request):
    """Save IO designer assignments and JB configuration."""
    body = await request.json()
    session.io_assignments = body.get("assignments", {})
    session.jb_config = body.get("jb_config", {})
    return {"ok": True}


@router.get("/io-list")
def download_io_list():
    """Generate io_list.xlsx from current plant.json session and return for download."""
    if session.plant_model is None:
        raise HTTPException(400, "No plant.json loaded — upload via POST /api/plant first")

    from tools.io_list_gen import generate_io_list

    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
        json.dump(session.plant_model, f)
        plant_path = Path(f.name)

    out_dir = Path(tempfile.gettempdir()) / "tia_io_lists"
    out_dir.mkdir(exist_ok=True)
    project_name = session.plant_model.get("project", {}).get("name", "io_list")
    out_path = out_dir / f"{project_name}.xlsx"

    assignments = session.io_assignments if session.io_assignments else None
    jb_config = session.jb_config if session.jb_config else None

    try:
        generate_io_list(plant_path, out_path, assignments=assignments, jb_config=jb_config)
    finally:
        plant_path.unlink(missing_ok=True)

    return FileResponse(
        path=str(out_path),
        filename=f"{project_name}_IO_List.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/io-list/summary")
def io_list_summary():
    """Return IO count summary for current session without generating xlsx."""
    if not session.parsed_rows:
        raise HTTPException(400, "No rows loaded")

    rows = session.parsed_rows
    from collections import Counter
    by_type = Counter(r.io_type for r in rows)

    return {
        "total_signals": len(rows),
        "di": by_type.get("DI", 0),
        "do": by_type.get("DO", 0),
        "ai": by_type.get("AI", 0),
        "ao": by_type.get("AO", 0),
    }
