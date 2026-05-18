"""
Read Excel IO list (sheet PLC_TAGS) or CSV -> list[Row].

Used by generate_sources, generate_tag_tables, and resolve_devices.
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import openpyxl

_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_ROOT))


@dataclass
class Row:
    cpu: str
    area: str
    device_type: str
    device_n: str
    instance: str            # device path, colon UDT override stripped
    udt_override: str | None
    tag_name: str
    tag_table: str
    io_type: str             # DI / DO / AI / AO
    data_type: str           # BOOL / INT / DINT / REAL / WORD
    address: str             # %I0.0 / %Q0.0 / %IW100 ...
    comment: str


def _str(val) -> str:
    return str(val).strip() if val is not None else ""


def _parse_row_dicts(headers: list[str], row_dicts: Iterable[dict]) -> list[Row]:
    """Shared parsing logic for xlsx and csv readers."""
    required = {"CPU", "Tag_Name", "Tag_Table", "IO_Type", "Data_Type"}
    missing = required - set(headers)
    if missing:
        raise ValueError(f"Missing columns in IO list: {sorted(missing)}")

    result: list[Row] = []
    for data in row_dicts:
        cpu = _str(data.get("CPU"))
        if not cpu:
            continue

        raw_instance = _str(data.get("Instance"))
        udt_override: str | None = None
        instance = raw_instance
        if ":" in raw_instance:
            pre, post = raw_instance.split(":", 1)
            if "." not in pre:
                instance = pre.strip()
                udt_override = post.strip()
            else:
                instance = pre.strip()

        result.append(Row(
            cpu=cpu,
            area=_str(data.get("Area")),
            device_type=_str(data.get("Device_Type")),
            device_n=_str(data.get("Device_N")),
            instance=instance,
            udt_override=udt_override,
            tag_name=_str(data.get("Tag_Name")),
            tag_table=_str(data.get("Tag_Table")),
            io_type=_str(data.get("IO_Type")).upper(),
            data_type=_str(data.get("Data_Type")).upper(),
            address=_str(data.get("Address")),
            comment=_str(data.get("Comment")),
        ))

    return result


def _read_xlsx(path: Path) -> list[Row]:
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    if "PLC_TAGS" not in wb.sheetnames:
        raise ValueError(f"Sheet 'PLC_TAGS' not found in {path}")
    ws = wb["PLC_TAGS"]

    rows_iter = ws.iter_rows(values_only=True)
    raw_headers = next(rows_iter)
    headers = [str(v).strip() if v is not None else "" for v in raw_headers]

    row_dicts = (
        {headers[i]: row[i] for i in range(min(len(headers), len(row)))}
        for row in rows_iter
    )
    result = _parse_row_dicts(headers, row_dicts)
    wb.close()
    return result


def _read_csv(path: Path) -> list[Row]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(f, dialect=dialect)
        headers = list(reader.fieldnames or [])
        row_dicts = list(reader)
    return _parse_row_dicts(headers, row_dicts)


def read_io_list(path: Path) -> list[Row]:
    """Parse IO list from .xlsx or .csv. All rows returned; Instance may be empty."""
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xls"):
        return _read_xlsx(path)
    elif suffix == ".csv":
        return _read_csv(path)
    else:
        raise ValueError(f"Unsupported file type '{suffix}': use .xlsx or .csv")


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and summarize an IO list xlsx or csv")
    parser.add_argument("--input", required=True, help="Path to IO list (.xlsx or .csv)")
    args = parser.parse_args()

    path = Path(args.input)
    if not path.exists():
        sys.exit(f"File not found: {path}")

    rows = read_io_list(path)
    cpus = sorted({r.cpu for r in rows})
    print(f"Rows loaded    : {len(rows)}")
    print(f"CPUs           : {', '.join(cpus)}")
    mapped = [r for r in rows if r.instance]
    print(f"Mapped devices : {len(mapped)}")
    for cpu in cpus:
        devices = sorted({r.instance.split('.')[0] for r in mapped if r.cpu == cpu and r.instance})
        print(f"  [{cpu}] {len(devices)} device(s): {', '.join(devices)}")


if __name__ == "__main__":
    main()
