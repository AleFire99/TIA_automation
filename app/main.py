"""NTE Process TIA Configurator — FastAPI backend."""
from __future__ import annotations

import webbrowser
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.routes import (  # noqa: F401
    config,
    devices,
    dialog,
    files,
    manifest,
    pipeline,
    plant,
    io_list,
    aml_check,
    doc_gen,
)

app = FastAPI(title="NTE Process TIA Configurator", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173",
                   "http://localhost:5174", "http://127.0.0.1:5174"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(plant.router,     prefix="/api")
app.include_router(io_list.router,   prefix="/api")
app.include_router(aml_check.router, prefix="/api")
app.include_router(doc_gen.router,   prefix="/api")
app.include_router(files.router,     prefix="/api")
app.include_router(devices.router,   prefix="/api")
app.include_router(dialog.router,    prefix="/api")
app.include_router(manifest.router,  prefix="/api")
app.include_router(config.router,    prefix="/api")
app.include_router(pipeline.router,  prefix="/api")

# Serve built frontend (production)
STATIC = Path(__file__).parent / "static"
if STATIC.exists() and (STATIC / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(STATIC / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):
        index = STATIC / "index.html"
        return FileResponse(str(index))


if __name__ == "__main__":
    port = 8765
    webbrowser.open(f"http://localhost:{port}")
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, reload=False)
