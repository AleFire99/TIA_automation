"""Device resolution routes."""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.state import session

router = APIRouter(tags=["devices"])


class DevicePatch(BaseModel):
    path: str | None = None
    tag: str | None = None
    udt: str | None = None
    status: str | None = None


@router.get("/devices")
def get_devices():
    return [_d(d) for d in session.devices]


@router.patch("/devices/{idx}")
def patch_device(idx: int, body: DevicePatch):
    matches = [d for d in session.devices if d.idx == idx]
    if not matches:
        raise HTTPException(404, f"Device {idx} not found")
    d = matches[0]
    if body.path is not None:
        d.path = body.path
    if body.tag is not None:
        d.tag = body.tag
    if body.udt is not None:
        d.udt = body.udt
        d.status = "Resolved" if body.udt else "Unresolved"
    if body.status is not None:
        d.status = body.status
    return _d(d)


def _d(d) -> dict:
    tag = d.tag
    area = d.path.split(".")[0] if "." in d.path else ""
    signals = [
        {"io_type": r.io_type, "address": r.address, "tag_name": r.tag_name, "comment": r.comment}
        for r in session.parsed_rows
        if r.instance and r.instance.split(".")[0] == tag and r.area == area
    ]
    return {"idx": d.idx, "path": d.path, "tag": d.tag,
            "udt": d.udt, "sigs": d.sigs, "status": d.status, "signals": signals}
