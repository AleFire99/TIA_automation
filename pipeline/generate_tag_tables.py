"""
Generate PLC tag table XML files from an Excel IO list.

Outputs under generated/<project>/PLC_1/PLC tags/<CPU>/<Tag_Table>.xml
in TIA Portal V20 Document format.

Usage:
    uv run python automation/io_pipeline/generate_tag_tables.py --project my_project
    uv run python automation/io_pipeline/generate_tag_tables.py --project my_project --eio io_lists/my_project.xlsx
    uv run python automation/io_pipeline/generate_tag_tables.py --project my_project --dry-run
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

import config as cfg
from pipeline.parse import Row, read_io_list

_ADDR_RE = re.compile(r"^%[IQM]\w+(\.\d+)?$")

_VALID_IO_TYPES   = {"DI", "DO", "AI", "AO"}
_VALID_DATA_TYPES = {"BOOL", "INT", "DINT", "REAL", "WORD"}

_TIA_DATA_TYPES = {
    "BOOL": "Bool",
    "INT": "Int",
    "DINT": "DInt",
    "REAL": "Real",
    "WORD": "Word",
}


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate(rows: list[Row]) -> tuple[list[str], list[str], set[str]]:
    """Returns (errors, warnings, skip_tags).

    Rows with missing/invalid Address are warned and excluded from XML.
    Errors (bad IO_Type, Data_Type, duplicates) must be fixed before generating.
    """
    errors: list[str] = []
    warnings: list[str] = []
    skip_tags: set[str] = set()

    for r in rows:
        if not r.tag_name:
            errors.append(f"[{r.cpu}] Empty Tag_Name")
            continue

        prefix = f"[{r.cpu}] {r.tag_name}"

        if not _ADDR_RE.match(r.address):
            warnings.append(f"{prefix}: Address '{r.address}' missing or invalid — SKIPPED")
            skip_tags.add(r.tag_name)
            continue

        if r.io_type not in _VALID_IO_TYPES:
            errors.append(f"{prefix}: IO_Type '{r.io_type}' not in {sorted(_VALID_IO_TYPES)}")
        if r.data_type not in _VALID_DATA_TYPES:
            errors.append(f"{prefix}: Data_Type '{r.data_type}' not in {sorted(_VALID_DATA_TYPES)}")

    # Duplicate Tag_Name within CPU
    seen: dict[tuple[str, str], int] = {}
    for r in rows:
        if r.tag_name in skip_tags:
            continue
        key = (r.cpu, r.tag_name)
        seen[key] = seen.get(key, 0) + 1
    for (cpu, tag), count in seen.items():
        if count > 1:
            errors.append(f"DUPLICATE Tag_Name '{tag}' in CPU '{cpu}' ({count} occurrences)")

    return errors, warnings, skip_tags


# ---------------------------------------------------------------------------
# XML builder — TIA V20 Document format
# ---------------------------------------------------------------------------

def _build_xml(table_name: str, tag_rows: list[Row]) -> str:
    root = ET.Element("Document")
    ET.SubElement(root, "Engineering", {"version": "V20"})

    table = ET.SubElement(root, "SW.Tags.PlcTagTable", {"ID": "0"})
    al = ET.SubElement(table, "AttributeList")
    ET.SubElement(al, "Name").text = table_name

    obj_list = ET.SubElement(table, "ObjectList")

    for i, r in enumerate(tag_rows):
        base     = 1 + i * 3
        tag_id   = format(base,     "X")
        cmt_id   = format(base + 1, "X")
        item_id  = format(base + 2, "X")

        tag_el = ET.SubElement(obj_list, "SW.Tags.PlcTag", {
            "ID": tag_id, "CompositionName": "Tags"
        })
        attrs = ET.SubElement(tag_el, "AttributeList")
        ET.SubElement(attrs, "DataTypeName").text   = _TIA_DATA_TYPES.get(r.data_type, "Bool")
        ET.SubElement(attrs, "LogicalAddress").text = r.address
        ET.SubElement(attrs, "Name").text           = r.tag_name

        tag_objs = ET.SubElement(tag_el, "ObjectList")
        ml = ET.SubElement(tag_objs, "MultilingualText", {
            "ID": cmt_id, "CompositionName": "Comment"
        })
        ml_objs = ET.SubElement(ml, "ObjectList")
        ml_item = ET.SubElement(ml_objs, "MultilingualTextItem", {
            "ID": item_id, "CompositionName": "Items"
        })
        ml_attrs = ET.SubElement(ml_item, "AttributeList")
        ET.SubElement(ml_attrs, "Culture").text = "en-US"
        txt = ET.SubElement(ml_attrs, "Text")
        if r.comment:
            txt.text = r.comment

    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(root, encoding="unicode")


# ---------------------------------------------------------------------------
# Stage tag XML files
# ---------------------------------------------------------------------------

def stage_tag_tables(
    rows: list[Row],
    skip_tags: set[str],
    out_tags_root: Path,
) -> int:
    """Write one XML per (CPU, Tag_Table) under out_tags_root/<CPU>/.

    Returns total number of tags written.
    """
    active = [r for r in rows if r.tag_name not in skip_tags and r.tag_table]

    by_cpu_table: dict[tuple[str, str], list[Row]] = {}
    for r in active:
        by_cpu_table.setdefault((r.cpu, r.tag_table), []).append(r)

    total = 0
    for (cpu, table_name), group in sorted(by_cpu_table.items()):
        out_dir = out_tags_root / cpu
        out_dir.mkdir(parents=True, exist_ok=True)
        xml_path = out_dir / f"{table_name}.xml"
        xml_path.write_text(_build_xml(table_name, group), encoding="utf-8")
        total += len(group)
        print(f"  [{cpu}] {table_name}.xml — {len(group)} tags")

    return total


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate PLC tag table XML files from IO list"
    )
    parser.add_argument("--project", required=True, help="Project name")
    parser.add_argument(
        "--eio",
        default=str(cfg.DEFAULT_EIO_PATH),
        help="Path to IO list xlsx",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and report only; do not write files",
    )
    args = parser.parse_args()

    eio_path = Path(args.eio)
    if not eio_path.exists():
        sys.exit(f"IO list not found: {eio_path}")

    print(f"Reading IO list: {eio_path}")
    rows = read_io_list(eio_path)
    print(f"  {len(rows)} rows")

    errors, warnings, skip_tags = validate(rows)

    if warnings:
        print(f"\n{len(warnings)} warning(s):")
        for w in warnings:
            print(f"  [WARN] {w}")

    if errors:
        print(f"\n{len(errors)} error(s) — fix before generating:")
        for e in errors:
            print(f"  [ERROR] {e}")
        sys.exit(1)

    print(f"Validation passed — {len(rows) - len(skip_tags)} tags ready.")

    if args.dry_run:
        print("[dry-run] No files written.")
        return

    out_tags_root = cfg.GENERATED_DIR / args.project / "PLC_1" / "PLC tags"
    print(f"\nWriting tag tables to {out_tags_root.relative_to(cfg.ROOT)} ...")
    total = stage_tag_tables(rows, skip_tags, out_tags_root)
    print(f"\n{total} tags written.")


if __name__ == "__main__":
    main()
