"""Central path constants for tia-automation."""

import os
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent

# ─── Knowledge repo — manifest source of truth ───────────────────────────────
# Primary: path configured in config.toml [knowledge].manifest_path
# Fallback: dist/library_manifest.json in this repo (local copy)
def _resolve_manifest() -> Path:
    toml_path = ROOT / "config.toml"
    if toml_path.exists():
        with toml_path.open("rb") as f:
            data = tomllib.load(f)
        raw = data.get("knowledge", {}).get("manifest_path", "")
        if raw:
            p = Path(raw)
            if not p.is_absolute():
                p = ROOT / p
            p = p.resolve()
            if p.exists():
                return p
    return ROOT / "dist" / "library_manifest.json"

MANIFEST_PATH = _resolve_manifest()

# ─── AleFire-Library ────────────────────────────────────────────────────────
def _resolve_library() -> Path:
    toml_path = ROOT / "config.toml"
    if toml_path.exists():
        with toml_path.open("rb") as f:
            data = tomllib.load(f)
        raw = data.get("knowledge", {}).get("library_path", "")
        if raw:
            p = Path(raw)
            if not p.is_absolute():
                p = ROOT / p
            return p.resolve()
    return Path(os.getenv("TIA_LIBRARY_PATH", ""))

LIBRARY_PATH = _resolve_library()

# ─── Target project (automation) ────────────────────────────────────────────
TIA_PROJECT_PATH = Path(os.getenv("TIA_PROJECT_PATH", ""))
TIA_PLC_NAME     = os.getenv("TIA_PLC_NAME", "PLC_1")

# ─── TIA Portal API paths (for pythonnet/Openness — V21) ────────────────────
TIA_PUBLIC_API = Path(r"C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48")
TIA_BIN_API    = Path(r"C:\Program Files\Siemens\Automation\Portal V21\Bin\PublicAPI")

# ─── Library sources (from tia-knowledge — for --import-library fallback) ────
def _resolve_knowledge_sources() -> tuple[Path, Path]:
    toml_path = ROOT / "config.toml"
    if toml_path.exists():
        with toml_path.open("rb") as f:
            data = tomllib.load(f)
        k = data.get("knowledge", {})
        fb  = k.get("fb_sources", "")
        udt = k.get("udt_sources", "")
        if fb and udt:
            fb_p  = Path(fb)  if Path(fb).is_absolute()  else ROOT / fb
            udt_p = Path(udt) if Path(udt).is_absolute() else ROOT / udt
            return fb_p.resolve(), udt_p.resolve()
    # fallback: assume tia-knowledge is a sibling directory
    knowledge = (ROOT.parent / "tia-knowledge").resolve()
    return knowledge / "sources" / "FBs", knowledge / "sources" / "UDTs"

FB_SOURCES, UDT_SOURCES = _resolve_knowledge_sources()

# ─── Automation pipeline ─────────────────────────────────────────────────────
IO_LISTS_DIR  = ROOT / "io_lists"
GENERATED_DIR = ROOT / "generated"

DEFAULT_EIO_PATH = IO_LISTS_DIR / "template_io_list.xlsx"
DEFAULT_AML_PATH = IO_LISTS_DIR / "hardware.aml"

AML_LOG_PATH   = GENERATED_DIR / "import.log"
REPORT_PATH    = GENERATED_DIR / "tag_import_report.csv"
TAG_IMPORT_DIR = GENERATED_DIR / "tag_import"
