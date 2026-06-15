"""AML check route — cross-validate current IO list session against uploaded AML."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.state import session

router = APIRouter(tags=["aml-check"])


@router.post("/aml-check")
async def run_aml_check():
    """Cross-validate IO list (with CPU assignments) against AML hardware config.

    AML must be uploaded first via POST /upload/aml.
    Returns JSON validation report.
    """
    if not session.parsed_rows:
        raise HTTPException(
            400,
            "No IO list data — upload plant.json or IO list first",
        )
    if session.aml_path is None or not Path(session.aml_path).exists():
        raise HTTPException(
            400,
            "No AML loaded — upload via Hardware tab first",
        )

    try:
        from app.aml_parser import parse_aml
        from tools.aml_check import check_io_list

        aml_data = parse_aml(session.aml_path)
        session.aml_stations = aml_data.get("stations", [])
        result = check_io_list(session.parsed_rows, aml_data)
    except Exception as exc:
        raise HTTPException(500, f"AML check failed: {exc}")

    return result.to_dict()
