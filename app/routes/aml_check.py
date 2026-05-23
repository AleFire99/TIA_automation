"""AML check route — cross-validate current plant session against uploaded AML."""
from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile, File

from app.state import session

router = APIRouter(tags=["aml-check"])


@router.post("/aml-check")
async def run_aml_check(aml_file: UploadFile = File(...)):
    """
    Cross-validate current plant.json against an uploaded AML hardware config.
    Returns JSON validation report.
    """
    if session.plant_model is None:
        raise HTTPException(400, "No plant.json loaded — upload via POST /api/plant first")

    import json as _json
    content = await aml_file.read()

    # Write both to temp files
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as fp:
        _json.dump(session.plant_model, fp)
        plant_path = Path(fp.name)

    with tempfile.NamedTemporaryFile(suffix=".aml", delete=False, mode="wb") as fa:
        fa.write(content)
        aml_path = Path(fa.name)

    try:
        from tools.aml_check import check
        result = check(plant_path, aml_path)
    except Exception as exc:
        raise HTTPException(500, f"AML check failed: {exc}")
    finally:
        plant_path.unlink(missing_ok=True)
        aml_path.unlink(missing_ok=True)

    return result.to_dict()
