"""AML check route — cross-validate current IO list session against uploaded AML."""
from __future__ import annotations

import dataclasses
from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.state import session

router = APIRouter(tags=["aml-check"])


def _rows_with_assignments(rows, assignments: dict):
    """Return rows with CPU filled from io_assignments (falls back to r.cpu)."""
    out = []
    for r in rows:
        top = r.instance.split(".")[0] if r.instance else ""
        dev_path = f"{r.area}.{top}" if r.area else top
        cpu = (assignments.get(dev_path) or {}).get("cpu", "") or r.cpu
        out.append(dataclasses.replace(r, cpu=cpu))
    return out


@router.post("/aml-check")
async def run_aml_check():
    """Cross-validate IO list (with CPU assignments) against AML hardware config.

    AML must be uploaded first via POST /upload/aml.
    Returns JSON validation report.
    """
    if not session.parsed_rows:
        raise HTTPException(
            400,
            "No IO list data — upload plant.json and complete IO List step first",
        )
    if session.aml_path is None or not Path(session.aml_path).exists():
        raise HTTPException(
            400,
            "No AML loaded — upload via Hardware Check tab first",
        )

    try:
        from app.aml_parser import parse_aml
        from tools.aml_check import check_io_list

        aml_data = parse_aml(session.aml_path)
        session.aml_stations = aml_data.get("stations", [])

        rows_with_cpu = _rows_with_assignments(session.parsed_rows, session.io_assignments)
        result = check_io_list(rows_with_cpu, aml_data)
    except Exception as exc:
        raise HTTPException(500, f"AML check failed: {exc}")

    return result.to_dict()
