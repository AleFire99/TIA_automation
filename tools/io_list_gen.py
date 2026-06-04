"""
IO list generator: plant.json → io_list.xlsx / csv

Output matches the existing parse.py sheet format (sheet "PLC_TAGS") so that
the generated xlsx can be filled by the engineer and round-tripped back through
parse.read_io_list().

CLI:
    uv run python tools/io_list_gen.py --plant plant.json [--output io_lists/out.xlsx]

CPU, Tag_Table, and Address cells are empty (assigned in IO list phase) and highlighted
light-blue as a reminder for the engineer to fill them in.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.plant_model import load_plant_json, plant_model_to_rows
from pipeline.parse import Row

_HEADERS = [
    "CPU", "Area", "Device_Type", "Device_N",
    "Instance", "Tag_Name", "Tag_Table",
    "IO_Type", "Data_Type", "Address", "Comment",
]

_HEADERS_WITH_JB = [
    "CPU", "JB", "Area", "Device_Type", "Device_N",
    "Instance", "Tag_Name", "Tag_Table",
    "IO_Type", "Data_Type", "Address", "Comment",
]

_LIGHT_BLUE = PatternFill("solid", fgColor="BDD7EE")
_HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
_HEADER_FONT = Font(bold=True, color="FFFFFF", name="Calibri", size=10)
_CELL_FONT = Font(name="Calibri", size=10)
_THIN = Side(style="thin", color="CCCCCC")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)

_IO_TYPE_ORDER = ["DI", "DO", "AI", "AO"]

_SECTION_LABELS = {
    "DI": "Digital Inputs (DI)",
    "DO": "Digital Outputs (DO)",
    "AI": "Analog Inputs (AI)",
    "AO": "Analog Outputs (AO)",
}

_SECTION_FILLS = {
    "DI": PatternFill("solid", fgColor="F5C6C6"),
    "DO": PatternFill("solid", fgColor="D4C6F5"),
    "AI": PatternFill("solid", fgColor="FDECC8"),
    "AO": PatternFill("solid", fgColor="C6F0D6"),
}
_SECTION_FONT = Font(bold=True, name="Calibri", size=10)


def _dev_path(r: Row) -> str:
    top = r.instance.split(".")[0] if r.instance else ""
    return f"{r.area}.{top}" if r.area else top


def _row_to_dict(
    r: Row,
    headers: list[str],
    has_assignments: bool,
    assignments: dict,
    addresses: dict | None = None,
) -> dict:
    addr = (addresses or {}).get(r.tag_name) or r.address or ""
    if has_assignments:
        asgn = assignments.get(_dev_path(r), {})
        return {
            "CPU": asgn.get("cpu", ""),
            "JB": asgn.get("jb", "") or "",
            "Area": r.area,
            "Device_Type": r.device_type,
            "Device_N": r.device_n,
            "Instance": r.instance,
            "Tag_Name": r.tag_name,
            "Tag_Table": r.tag_table,
            "IO_Type": r.io_type,
            "Data_Type": r.data_type,
            "Address": addr,
            "Comment": r.comment,
        }
    else:
        return {
            "CPU": r.cpu,
            "Area": r.area,
            "Device_Type": r.device_type,
            "Device_N": r.device_n,
            "Instance": r.instance,
            "Tag_Name": r.tag_name,
            "Tag_Table": r.tag_table,
            "IO_Type": r.io_type,
            "Data_Type": r.data_type,
            "Address": addr,
            "Comment": r.comment,
        }


def _ordered_rows(
    all_rows: list[Row],
    assignments: dict,
    device_order: dict,
    spares: dict,
) -> list[Row | None]:
    """Return rows in assignment order. None sentinels mark spare rows.

    Unassigned/unordered devices are appended at the end in original order.
    """
    used: set[str] = set()
    result: list[Row | None] = []

    for cpu_name, jb_map in device_order.items():
        for jb_name, paths in jb_map.items():
            for dev_path in paths:
                used.add(dev_path)
                for r in all_rows:
                    if _dev_path(r) == dev_path:
                        result.append(r)
            n = (spares.get(cpu_name) or {}).get(jb_name, 0)
            result.extend([None] * n)

    for r in all_rows:
        if _dev_path(r) not in used:
            result.append(r)

    return result


def _write_data_row(
    ws,
    row_idx: int,
    r: Row,
    headers: list[str],
    has_assignments: bool,
    assignments: dict,
    engineer_cols: set[int],
    addresses: dict | None = None,
) -> None:
    d = _row_to_dict(r, headers, has_assignments, assignments, addresses)
    for col, h in enumerate(headers, 1):
        val = d[h]
        cell = ws.cell(row=row_idx, column=col, value=val)
        cell.font = _CELL_FONT
        cell.border = _BORDER
        if col in engineer_cols and not val:
            cell.fill = _LIGHT_BLUE


def _write_spare_row(ws, row_idx: int, headers: list[str], io_type: str = "") -> None:
    for col, h in enumerate(headers, 1):
        val = "SPARE" if h == "Comment" else (io_type if h == "IO_Type" else "")
        cell = ws.cell(row=row_idx, column=col, value=val)
        cell.font = _CELL_FONT
        cell.border = _BORDER
        if h in ("CPU", "Tag_Table", "Address", "JB") and not val:
            cell.fill = _LIGHT_BLUE


def _write_section_header(ws, row_idx: int, headers: list[str], io_type: str) -> None:
    label = _SECTION_LABELS.get(io_type, io_type)
    fill = _SECTION_FILLS.get(io_type, PatternFill("solid", fgColor="EEEEEE"))
    for col in range(1, len(headers) + 1):
        cell = ws.cell(row=row_idx, column=col, value=(label if col == 1 else ""))
        cell.fill = fill
        cell.font = _SECTION_FONT
        cell.border = _BORDER


def generate_io_list(
    plant_path: Path,
    output_path: Path,
    assignments: dict | None = None,
    jb_config: dict | None = None,
    device_order: dict | None = None,
    spares: dict | None = None,
    addresses: dict | None = None,
) -> int:
    """Generate io_list.xlsx from plant.json.

    Returns number of rows written (excluding header, including spare rows).
    """
    data = load_plant_json(plant_path)
    rows = plant_model_to_rows(data)

    has_assignments = bool(assignments)
    headers = _HEADERS_WITH_JB if has_assignments else _HEADERS
    widths = ([14, 12] + [10, 12, 10, 20, 30, 18, 9, 11, 12, 40]
              if has_assignments else [14, 10, 12, 10, 20, 30, 18, 9, 11, 12, 40])

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "PLC_TAGS"

    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center")
        cell.border = _BORDER

    for col, w in enumerate(widths, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = w

    engineer_cols = {headers.index("CPU") + 1, headers.index("Tag_Table") + 1, headers.index("Address") + 1}
    if has_assignments:
        engineer_cols.add(headers.index("JB") + 1)

    ordered = (
        _ordered_rows(rows, assignments or {}, device_order, spares or {})
        if (has_assignments and device_order)
        else list(rows)
    )

    from collections import defaultdict
    real_rows = [r for r in ordered if r is not None]
    spare_rows = [r for r in ordered if r is None]
    by_type: dict[str, list[Row]] = defaultdict(list)
    for r in real_rows:
        by_type[r.io_type].append(r)

    row_idx = 2
    n = 0
    for io_type in _IO_TYPE_ORDER:
        section = by_type.get(io_type, [])
        if not section:
            continue
        _write_section_header(ws, row_idx, headers, io_type)
        row_idx += 1
        for r in section:
            _write_data_row(ws, row_idx, r, headers, has_assignments, assignments or {}, engineer_cols, addresses)
            row_idx += 1
            n += 1
    for _ in spare_rows:
        _write_spare_row(ws, row_idx, headers)
        row_idx += 1
        n += 1

    ws.freeze_panes = "A2"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return n


def generate_io_list_csv(
    plant_path: Path,
    assignments: dict | None = None,
    jb_config: dict | None = None,
    device_order: dict | None = None,
    spares: dict | None = None,
    addresses: dict | None = None,
) -> str:
    """Generate IO list as CSV string. Same logic as xlsx but no styling."""
    import io
    import csv as csv_mod

    data = load_plant_json(plant_path)
    rows = plant_model_to_rows(data)

    has_assignments = bool(assignments)
    headers = _HEADERS_WITH_JB if has_assignments else _HEADERS

    ordered = (
        _ordered_rows(rows, assignments or {}, device_order, spares or {})
        if (has_assignments and device_order)
        else list(rows)
    )

    from collections import defaultdict
    real_rows = [r for r in ordered if r is not None]
    spare_rows = [r for r in ordered if r is None]
    by_type: dict[str, list] = defaultdict(list)
    for r in real_rows:
        by_type[r.io_type].append(r)

    buf = io.StringIO()
    writer = csv_mod.DictWriter(buf, fieldnames=headers, lineterminator="\r\n")
    writer.writeheader()

    for io_type in _IO_TYPE_ORDER:
        section = by_type.get(io_type, [])
        if not section:
            continue
        writer.writerow({h: (_SECTION_LABELS[io_type] if h == headers[0] else "") for h in headers})
        for r in section:
            writer.writerow(_row_to_dict(r, headers, has_assignments, assignments or {}, addresses))
    for _ in spare_rows:
        writer.writerow({h: ("SPARE" if h == "Comment" else "") for h in headers})

    return buf.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate IO list xlsx from plant.json")
    parser.add_argument("--plant", required=True, help="Path to plant.json")
    parser.add_argument("--output", default=None, help="Output .xlsx path (default: io_lists/<project>.xlsx)")
    args = parser.parse_args()

    plant_path = Path(args.plant)
    if not plant_path.exists():
        sys.exit(f"plant.json not found: {plant_path}")

    if args.output:
        out = Path(args.output)
    else:
        import json
        with open(plant_path, encoding="utf-8") as f:
            name = json.load(f).get("project", {}).get("name", "io_list")
        out = Path("io_lists") / f"{name}.xlsx"

    n = generate_io_list(plant_path, out)
    print(f"Written {n} rows -> {out}")


if __name__ == "__main__":
    main()
