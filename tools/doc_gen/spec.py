"""
Software specification generator.

CLI:
    uv run python tools/doc_gen/spec.py --plant plant.json [--lang it|en] [--format pdf|markdown]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from pipeline.manifest_client import fetch_manifest_from_config
from pipeline.plant_model import load_plant_json
from pipeline.render_docs import render_document

_TEMPLATE = Path(__file__).resolve().parent.parent.parent / "doc_templates" / "spec.yaml"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate software specification from plant.json")
    parser.add_argument("--plant", required=True)
    parser.add_argument("--output", default=None, help="Output path (default: docs/<project>_spec.md or .pdf)")
    parser.add_argument("--format", choices=["markdown", "pdf"], default="markdown",
                        help="Output format: markdown (default) or pdf")
    parser.add_argument("--lang", choices=["it", "en"], default="it",
                        help="Output language: it (Italian, default) or en (English)")
    args = parser.parse_args()

    plant_path = Path(args.plant)
    if not plant_path.exists():
        sys.exit(f"plant.json not found: {plant_path}")

    plant = load_plant_json(plant_path)
    manifest = fetch_manifest_from_config()

    name = plant["project"]["name"]
    suffix = ".pdf" if args.format == "pdf" else ".md"

    if args.output:
        out = Path(args.output)
    else:
        out = Path("docs") / f"{name}_spec{suffix}"

    if args.format == "pdf":
        md_tmp = out.with_suffix(".md")
        render_document(_TEMPLATE, plant, manifest, md_tmp, lang=args.lang)
        from pipeline.render_pdf import render_pdf
        render_pdf(md_tmp, out)
        print(f"Specification written: {out}")
    else:
        render_document(_TEMPLATE, plant, manifest, out, lang=args.lang)
        print(f"Specification written: {out}")


if __name__ == "__main__":
    main()
