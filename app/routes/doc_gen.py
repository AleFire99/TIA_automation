"""Document generation routes — generate spec, network, and acceptance certificate."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.state import session

router = APIRouter(tags=["doc-gen"])

_OUT_DIR = Path(tempfile.gettempdir()) / "tia_docs"
_TEMPLATES = Path(__file__).resolve().parent.parent.parent / "doc_templates"


def _require_plant():
    if session.plant_model is None:
        raise HTTPException(400, "No plant.json loaded — upload via POST /api/plant first")


def _plant_tmp_path() -> Path:
    """Write session plant_model to a temp file and return its path."""
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
        json.dump(session.plant_model, f)
    return Path(f.name)


@router.post("/docs/spec")
def generate_spec(format: str = "markdown", lang: str = "it"):
    """
    Generate software specification from current plant.json session.

    format: "markdown" (default) → .md file
            "pdf"                → .pdf via pandoc + xelatex
    lang:   "it" (Italian, default) | "en" (English)
    """
    _require_plant()
    if format not in ("markdown", "pdf"):
        raise HTTPException(400, "format must be 'markdown' or 'pdf'")
    if lang not in ("it", "en"):
        raise HTTPException(400, "lang must be 'it' or 'en'")
    _OUT_DIR.mkdir(exist_ok=True)

    from pipeline.manifest_client import fetch_manifest_from_config
    from pipeline.render_docs import render_document

    plant = session.plant_model
    manifest = fetch_manifest_from_config()
    project_name = plant.get("project", {}).get("name", "project")
    md_path = _OUT_DIR / f"{project_name}_spec.md"

    render_document(_TEMPLATES / "spec.yaml", plant, manifest, md_path, lang=lang)

    if format == "pdf":
        from pipeline.render_pdf import render_pdf
        pdf_path = _OUT_DIR / f"{project_name}_spec.pdf"
        try:
            render_pdf(md_path, pdf_path)
        except RuntimeError as exc:
            raise HTTPException(500, f"PDF generation failed: {exc}")
        except FileNotFoundError as exc:
            raise HTTPException(500, f"PDF toolchain not available: {exc}")
        return FileResponse(
            path=str(pdf_path),
            filename=f"{project_name}_spec.pdf",
            media_type="application/pdf",
        )

    return FileResponse(path=str(md_path), filename=f"{project_name}_spec.md", media_type="text/markdown")


@router.post("/docs/network")
def generate_network():
    """Generate network architecture Markdown from current plant.json session."""
    _require_plant()
    _OUT_DIR.mkdir(exist_ok=True)

    from pipeline.manifest_client import fetch_manifest_from_config
    from pipeline.render_docs import render_document

    plant = session.plant_model
    manifest = fetch_manifest_from_config()
    project_name = plant.get("project", {}).get("name", "project")
    out_path = _OUT_DIR / f"{project_name}_network.md"

    render_document(_TEMPLATES / "network.yaml", plant, manifest, out_path)
    return FileResponse(path=str(out_path), filename=f"{project_name}_network.md", media_type="text/markdown")


@router.post("/docs/acceptance-cert")
def generate_acceptance_cert(language: str = "EN", fmt: str = "xlsx"):
    """Generate acceptance certificate from current plant.json session.

    fmt: "xlsx" (default) or "pdf"
    """
    _require_plant()
    if language.upper() not in ("EN", "IT"):
        raise HTTPException(400, "language must be EN or IT")
    if fmt not in ("xlsx", "pdf"):
        raise HTTPException(400, "fmt must be xlsx or pdf")
    _OUT_DIR.mkdir(exist_ok=True)

    plant_tmp = _plant_tmp_path()
    try:
        from tools.doc_gen.acceptance_cert.bridge import generate_from_plant
        out_path = generate_from_plant(
            plant_path=plant_tmp,
            output_dir=_OUT_DIR,
            language=language.upper(),
            fmt=fmt,
        )
    except RuntimeError as exc:
        raise HTTPException(500, f"PDF generation failed: {exc}")
    except Exception as exc:
        raise HTTPException(500, f"Acceptance certificate generation failed: {exc}")
    finally:
        plant_tmp.unlink(missing_ok=True)

    project_name = session.plant_model.get("project", {}).get("name", "project")
    if fmt == "pdf":
        return FileResponse(
            path=str(out_path),
            filename=f"{project_name}_AC.pdf",
            media_type="application/pdf",
        )
    return FileResponse(
        path=str(out_path),
        filename=f"{project_name}_AC.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
