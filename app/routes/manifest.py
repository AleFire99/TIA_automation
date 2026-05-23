"""Manifest routes — expose library_manifest.json to the frontend.

Uses manifest_client: tries tia-knowledge Docker HTTP first, falls back to filesystem.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
import config as cfg
from pipeline.manifest_client import fetch_manifest_from_config

router = APIRouter(tags=["manifest"])


@router.get("/manifest")
def get_manifest():
    manifest = fetch_manifest_from_config()
    if not manifest.get("udts") and not manifest.get("fbs"):
        raise HTTPException(503, "library_manifest.json not available — check tia-knowledge Docker or manifest_path")
    return manifest


@router.get("/manifest/udts")
def get_udts():
    manifest = get_manifest()
    return manifest.get("udts", {})


@router.get("/manifest/delta")
def get_delta():
    delta_path = cfg.MANIFEST_PATH.parent / "ingest_delta.json"
    if not delta_path.exists():
        raise HTTPException(404, "ingest_delta.json not found — run ingest.py in tia-knowledge first")
    return json.loads(delta_path.read_text(encoding="utf-8"))
