"""
Network architecture document generator.

CLI:
    uv run python tools/doc_gen/network.py --plant plant.json [--output docs/network.md]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from pipeline.manifest_client import fetch_manifest_from_config
from pipeline.plant_model import load_plant_json
from pipeline.render_docs import render_document

_TEMPLATE = Path(__file__).resolve().parent.parent.parent / "doc_templates" / "network.yaml"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate network architecture doc from plant.json")
    parser.add_argument("--plant", required=True)
    parser.add_argument("--output", default=None, help="Output .md path (default: docs/<project>_network.md)")
    args = parser.parse_args()

    plant_path = Path(args.plant)
    if not plant_path.exists():
        sys.exit(f"plant.json not found: {plant_path}")

    plant = load_plant_json(plant_path)
    manifest = fetch_manifest_from_config()

    if args.output:
        out = Path(args.output)
    else:
        name = plant["project"]["name"]
        out = Path("docs") / f"{name}_network.md"

    render_document(_TEMPLATE, plant, manifest, out)
    print(f"Network document written: {out}")


if __name__ == "__main__":
    main()
