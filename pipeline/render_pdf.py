"""
Markdown → PDF renderer using pandoc + XeLaTeX.

Requires:
    pandoc   (https://pandoc.org)
    xelatex  (MiKTeX or TeX Live)
    mmdc     (npm install -g @mermaid-js/mermaid-cli)  — only if Mermaid diagrams used

Usage:
    from pipeline.render_pdf import render_pdf
    render_pdf(md_path, output_path)
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

_PDF_DIR = Path(__file__).parent.parent / "doc_templates" / "pdf"
_TEMPLATE = _PDF_DIR / "specifica.tex"
_LUA_FILTER = _PDF_DIR / "mermaid.lua"
_ASSETS_DIR = _PDF_DIR / "assets"


def render_pdf(md_path: Path, output_path: Path) -> None:
    """
    Convert a Markdown file (with pandoc YAML front-matter) to PDF via XeLaTeX.

    Args:
        md_path:     Source .md file produced by render_document()
        output_path: Destination .pdf path

    Raises:
        FileNotFoundError: pandoc or xelatex not on PATH
        RuntimeError:      pandoc returned non-zero exit code
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    env = {**os.environ, "TEXINPUTS": str(_ASSETS_DIR) + os.pathsep}

    cmd = [
        "pandoc",
        str(md_path),
        "--output", str(output_path),
        "--template", str(_TEMPLATE),
        "--lua-filter", str(_LUA_FILTER),
        "--pdf-engine", "xelatex",
        "--standalone",
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        env=env,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"pandoc failed (exit {result.returncode}):\n{result.stderr}"
        )
