"""Pipeline configuration routes."""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.state import session, PipelineConfig

router = APIRouter(tags=["config"])


class ConfigBody(BaseModel):
    project_name: str = ""
    output_dir: str = ""
    dry_run: bool = False
    copy_lib_types: bool = True
    import_lib_blocks: bool = False


@router.get("/config")
def get_config():
    c = session.config
    return {
        "project_name": c.project_name,
        "output_dir": c.output_dir,
        "dry_run": c.dry_run,
        "copy_lib_types": c.copy_lib_types,
        "import_lib_blocks": c.import_lib_blocks,
        "plc_device": session.plc_device or "",
    }


@router.post("/config")
def save_config(body: ConfigBody):
    c = session.config
    c.project_name = body.project_name
    c.output_dir = body.output_dir
    c.dry_run = body.dry_run
    c.copy_lib_types = body.copy_lib_types
    c.import_lib_blocks = body.import_lib_blocks
    return get_config()
