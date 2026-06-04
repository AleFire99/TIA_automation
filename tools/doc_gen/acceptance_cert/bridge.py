"""
bridge.py — Convert plant.json to acceptance certificate project YAML, then call generate.py.

Mapping: plant.json device UDT / tag pattern → acceptance cert component type.

CLI:
    uv run python tools/doc_gen/acceptance_cert/bridge.py \
        --plant plant.json [--output output/] [--language EN|IT] [--dry-run]
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

import yaml

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent.parent.parent))

from pipeline.plant_model import load_plant_json

# ---------------------------------------------------------------------------
# UDT → component type mapping
# ---------------------------------------------------------------------------

_UDT_TO_COMPONENT: dict[str, str] = {
    "UDT_SS_Valve":        "butterfly_valve_ss",
    "UDT_DS_Valve":        "butterfly_valve_ds",
    "UDT_Pinch_Valve":     "pinch_valve",
    "UDT_Solenoid_valve":  "butterfly_valve_ss",  # closest available spec
    "UDT_Gate_Door":       "gate_door",
    "UDT_Pinch_diverter":  "pinch_diverter",
    "UDT_Filter_1_sleeve": "filter_1_sleeve",
    "UDT_Filter_2_sleeves":"filter_2_sleeves",
    "UDT_Load_cells":      "load_cells",
    "UDT_Nolvac":          "nol_vac",
    "UDT_Pipeline":        "pipeline",
}

# Tag pattern fallbacks when UDT is unknown
_TAG_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"^SB\d", re.I),  "bbu"),
    (re.compile(r"^P0\d", re.I),  "transporter"),
    (re.compile(r"^VC\d", re.I),  "nol_vac"),
    (re.compile(r"^FI\d", re.I),  "filter_1_sleeve"),
    (re.compile(r"^LC\d", re.I),  "load_cells"),
    (re.compile(r"^DV\d", re.I),  "pinch_diverter"),
    (re.compile(r"^XV\d", re.I),  "butterfly_valve_ss"),
]

# Component types available in the component library
_AVAILABLE_SPECS = {p.stem for p in (_HERE / "components" / "specs").glob("*.yaml")}


def _component_type(udt: str | None, tag: str) -> str | None:
    """Return component type for a device, or None if unknown."""
    if udt and udt in _UDT_TO_COMPONENT:
        ctype = _UDT_TO_COMPONENT[udt]
        if ctype in _AVAILABLE_SPECS:
            return ctype
    for pattern, ctype in _TAG_PATTERNS:
        if pattern.match(tag):
            if ctype in _AVAILABLE_SPECS:
                return ctype
    return None


def _build_component_entry(device: dict, area_name: str) -> dict | None:
    """Build one component dict for the project YAML areas[].components[]."""
    tag = device["tag"]
    udt = device.get("udt")
    ctype = _component_type(udt, tag)
    if ctype is None:
        return None

    entry: dict = {
        "type": ctype,
        "instance_id": f"{tag}.{area_name}" if area_name else tag,
        "tag_prefix": f".{area_name}" if area_name else "",
    }

    # Collect signal params from device signals for known param names
    params = _extract_params(device.get("signals", []))
    for child in device.get("child_devices", []):
        params.update(_extract_params(child.get("signals", [])))
    if params:
        entry["params"] = params

    return entry


_PARAM_DEVICE_TYPES: dict[str, str] = {
    "ZSL":  "zsl",
    "ZSH":  "zsh",
    "XY":   "solenoid",
    "XYA":  "solenoid_open",
    "XYB":  "solenoid_close",
    "PSL":  "psl",
    "PSH":  "psh",
}


def _extract_params(signals: list[dict]) -> dict:
    params: dict = {}
    for sig in signals:
        dtype = sig.get("device_type", "")
        dn = sig.get("device_n", "")
        param_key = _PARAM_DEVICE_TYPES.get(dtype.upper())
        if param_key:
            params[param_key] = f"{dtype}{dn}"
    return params


def plant_to_project_yaml(plant: dict, language: str = "EN") -> dict:
    """Convert plant.json dict → project YAML dict for acceptance cert generator."""
    proj = plant["project"]
    source = plant.get("source", {})

    project_meta = {
        "number": proj.get("name", ""),
        "customer": proj.get("customer") or "",
        "system": proj.get("description") or "",
        "date": date.today().isoformat(),
        "language": language.upper(),
    }

    areas: list[dict] = []
    section = 1

    # Always start with introduction
    areas.append({
        "area_id": "INTRO",
        "title_en": "Introduction",
        "title_it": "Introduzione",
        "section": section,
        "components": [{"type": "introduction", "instance_id": "", "tag_prefix": ""}],
    })
    section += 1

    for area in proj.get("areas", []):
        area_name = area.get("name", "")
        components: list[dict] = []

        for device in area.get("devices", []):
            comp = _build_component_entry(device, area_name)
            if comp:
                components.append(comp)

        if not components:
            continue

        areas.append({
            "area_id": area_name,
            "title_en": area.get("description") or area_name,
            "title_it": area.get("description") or area_name,
            "section": section,
            "components": components,
        })
        section += 1

    # Always append software verification section
    areas.append({
        "area_id": "SW",
        "title_en": "Software Verification",
        "title_it": "Verifica Software",
        "section": section,
        "components": [{"type": "software", "instance_id": "", "tag_prefix": ""}],
    })

    return {"project": project_meta, "areas": areas}


def generate_from_plant(
    plant_path: Path,
    output_dir: Path,
    language: str = "EN",
    dry_run: bool = False,
    fmt: str = "xlsx",
) -> Path:
    """
    Full pipeline: plant.json → project YAML → acceptance cert file.
    fmt: "xlsx" (default) or "pdf".
    Returns path to generated file (or project YAML if dry_run).
    """
    plant = load_plant_json(plant_path)
    proj_yaml = plant_to_project_yaml(plant, language=language)

    project_name = plant["project"]["name"]
    output_dir.mkdir(parents=True, exist_ok=True)

    yaml_path = output_dir / f"{project_name}_AC_project.yaml"
    with open(yaml_path, "w", encoding="utf-8") as f:
        yaml.dump(proj_yaml, f, allow_unicode=True, default_flow_style=False, sort_keys=False)

    if dry_run:
        print(f"[dry-run] Project YAML written: {yaml_path}")
        return yaml_path

    # Import generate module and run
    import importlib.util
    spec = importlib.util.spec_from_file_location("ac_generate", _HERE / "generate.py")
    ac_generate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ac_generate)

    if fmt == "pdf":
        out_path = output_dir / f"{project_name}_AC.pdf"
        ac_generate.write_pdf(proj_yaml, out_path)
        print(f"Acceptance certificate written: {out_path}")
        return out_path

    xlsx_path = output_dir / f"{project_name}_AC.xlsx"
    ac_generate.write_excel(proj_yaml, xlsx_path)
    print(f"Acceptance certificate written: {xlsx_path}")
    return xlsx_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate acceptance certificate from plant.json")
    parser.add_argument("--plant", required=True, help="Path to plant.json")
    parser.add_argument("--output", default="output", help="Output directory (default: output/)")
    parser.add_argument("--language", choices=["EN", "IT"], default="EN")
    parser.add_argument("--format", choices=["xlsx", "pdf"], default="xlsx", dest="fmt",
                        help="Output format: xlsx (default) or pdf")
    parser.add_argument("--dry-run", action="store_true", help="Write project YAML only, skip generation")
    args = parser.parse_args()

    plant_path = Path(args.plant)
    if not plant_path.exists():
        sys.exit(f"plant.json not found: {plant_path}")

    result = generate_from_plant(
        plant_path,
        output_dir=Path(args.output),
        language=args.language,
        dry_run=args.dry_run,
        fmt=args.fmt,
    )
    print(f"Done: {result}")


if __name__ == "__main__":
    main()
