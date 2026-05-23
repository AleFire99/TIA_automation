"""
IO list generator: plant.json → io_list.xlsx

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

# Make pipeline importable when run as script
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.plant_model import load_plant_json, plant_model_to_rows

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


def generate_io_list(
    plant_path: Path,
    output_path: Path,
    assignments: dict | None = None,
    jb_config: dict | None = None,
) -> int:
    """
    Generate io_list.xlsx from plant.json.

    If assignments provided ({device_path: {cpu, jb}}), fills CPU and JB columns
    from the designer state and adds a JB column after CPU.
    Returns number of rows written (excluding header).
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

    # Header row
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center")
        cell.border = _BORDER

    for col, w in enumerate(widths, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = w

    # Engineer-fill cols: always CPU + Tag_Table + Address; also JB when present
    _engineer_cols = {headers.index("CPU") + 1, headers.index("Tag_Table") + 1, headers.index("Address") + 1}
    if has_assignments:
        _engineer_cols.add(headers.index("JB") + 1)

    for row_idx, r in enumerate(rows, 2):
        if has_assignments:
            top = r.instance.split(".")[0] if r.instance else ""
            dev_path = f"{r.area}.{top}" if r.area else top
            asgn = (assignments or {}).get(dev_path, {})
            cpu_val = asgn.get("cpu", "")
            jb_val = asgn.get("jb", "") or ""
            values = [
                cpu_val, jb_val, r.area, r.device_type, r.device_n,
                r.instance, r.tag_name, r.tag_table,
                r.io_type, r.data_type, r.address or "", r.comment,
            ]
        else:
            values = [
                r.cpu, r.area, r.device_type, r.device_n,
                r.instance, r.tag_name, r.tag_table,
                r.io_type, r.data_type, r.address or "", r.comment,
            ]

        for col, val in enumerate(values, 1):
            cell = ws.cell(row=row_idx, column=col, value=val)
            cell.font = _CELL_FONT
            cell.border = _BORDER
            if col in _engineer_cols and not val:
                cell.fill = _LIGHT_BLUE

    ws.freeze_panes = "A2"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return len(rows)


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
