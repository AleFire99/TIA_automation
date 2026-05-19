"""Manifest routes — expose library_manifest.json to the frontend."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
import config as cfg

router = APIRouter(tags=["manifest"])


@router.get("/manifest")
def get_manifest():
    if not cfg.MANIFEST_PATH.exists():
        raise HTTPException(503, "library_manifest.json not found — run generate_docs.py first")
    return json.loads(cfg.MANIFEST_PATH.read_text(encoding="utf-8"))


@router.get("/manifest/udts")
def get_udts():
    manifest = get_manifest()
    return manifest.get("udts", {})


@router.get("/manifest/delta")
def get_delta():
    delta_path = cfg.MANIFEST_PATH.parent / "ingest_delta.json"
    if not delta_path.exists():
        raise HTTPException(404, "ingest_delta.json not found — run generate_docs.py first")
    return json.loads(delta_path.read_text(encoding="utf-8"))
