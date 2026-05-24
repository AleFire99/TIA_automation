"""Tests for tools/io_list_gen.py."""

import csv
import io
import json
from pathlib import Path

import openpyxl
import pytest

from tools.io_list_gen import generate_io_list, generate_io_list_csv

FIXTURE = Path(__file__).parent / "fixtures" / "plant_example.json"


@pytest.fixture
def out_xlsx(tmp_path):
    out = tmp_path / "test_io_list.xlsx"
    generate_io_list(FIXTURE, out)
    return out


def test_file_created(out_xlsx):
    assert out_xlsx.exists()


def test_sheet_name(out_xlsx):
    wb = openpyxl.load_workbook(out_xlsx, read_only=True)
    assert "PLC_TAGS" in wb.sheetnames
    wb.close()


def test_header_row(out_xlsx):
    wb = openpyxl.load_workbook(out_xlsx, read_only=True)
    ws = wb["PLC_TAGS"]
    headers = [cell.value for cell in next(ws.iter_rows(max_row=1, values_only=False))]
    wb.close()
    assert "CPU" in headers
    assert "Tag_Name" in headers
    assert "Address" in headers


def test_row_count(out_xlsx):
    wb = openpyxl.load_workbook(out_xlsx, read_only=True)
    ws = wb["PLC_TAGS"]
    data_rows = sum(1 for _ in ws.iter_rows(min_row=2, values_only=True))
    wb.close()
    assert data_rows == 14  # 11 signals + 3 IO-type section header rows (DI, DO, AI)


def test_cpu_column_empty(out_xlsx):
    """CPU column must be empty on data rows — CPU is assigned in IO list phase, not plant.json."""
    wb = openpyxl.load_workbook(out_xlsx, read_only=True)
    ws = wb["PLC_TAGS"]
    headers = [cell.value for cell in next(ws.iter_rows(max_row=1, values_only=False))]
    cpu_col = headers.index("CPU") + 1
    io_type_col = headers.index("IO_Type") + 1
    # Skip section header rows (IO_Type empty) — they write the section label into col 1
    cpu_values = [
        row[cpu_col - 1] for row in ws.iter_rows(min_row=2, values_only=True)
        if row[io_type_col - 1]
    ]
    wb.close()
    assert all(v is None or v == "" for v in cpu_values)


def test_address_column_empty(out_xlsx):
    """Address column must be empty on data rows — addresses are assigned in IO list phase."""
    wb = openpyxl.load_workbook(out_xlsx, read_only=True)
    ws = wb["PLC_TAGS"]
    headers = [cell.value for cell in next(ws.iter_rows(max_row=1, values_only=False))]
    addr_col = headers.index("Address") + 1
    io_type_col = headers.index("IO_Type") + 1
    # Skip section header rows
    addr_values = [
        row[addr_col - 1] for row in ws.iter_rows(min_row=2, values_only=True)
        if row[io_type_col - 1]
    ]
    wb.close()
    assert all(v is None or v == "" for v in addr_values)


def test_return_value():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "out.xlsx"
        n = generate_io_list(FIXTURE, out)
        assert n == 11


def test_assignments_adds_jb_column(tmp_path):
    """When assignments provided, JB column appears after CPU."""
    out = tmp_path / "assigned.xlsx"
    assignments = {
        "TR01.XV01": {"cpu": "ET 200SP", "jb": "JB01"},
        "TR01.XV02": {"cpu": "ET 200SP", "jb": "JB01"},
        "TR02.WT01": {"cpu": "ET 200SP", "jb": None},
    }
    n = generate_io_list(FIXTURE, out, assignments=assignments)
    assert n == 11
    wb = openpyxl.load_workbook(out, read_only=True)
    ws = wb["PLC_TAGS"]
    headers = [cell.value for cell in next(ws.iter_rows(max_row=1, values_only=False))]
    wb.close()
    assert "JB" in headers
    assert headers.index("JB") == headers.index("CPU") + 1


def test_assignments_fills_cpu_column(tmp_path):
    """Assigned devices have their CPU filled in the xlsx."""
    out = tmp_path / "assigned.xlsx"
    assignments = {"TR01.XV01": {"cpu": "ET 200SP", "jb": "JB01"}}
    generate_io_list(FIXTURE, out, assignments=assignments)
    wb = openpyxl.load_workbook(out, read_only=True)
    ws = wb["PLC_TAGS"]
    headers = [cell.value for cell in next(ws.iter_rows(max_row=1, values_only=False))]
    cpu_col = headers.index("CPU") + 1
    # XV01 has 3 signals (rows 2-4 in fixture order) — check all have cpu filled
    xv01_cpus = [
        row[headers.index("CPU")]
        for row in ws.iter_rows(min_row=2, values_only=True)
        if row[headers.index("Instance")] == "XV01"
    ]
    wb.close()
    assert all(v == "ET 200SP" for v in xv01_cpus)
    assert len(xv01_cpus) == 3


def test_device_ordering_respected(tmp_path):
    """device_order controls row sequence — XV02 before XV01 in JB output."""
    out = tmp_path / "ordered.xlsx"
    assignments = {
        "TR01.XV01": {"cpu": "ET 200SP", "jb": "JB01"},
        "TR01.XV02": {"cpu": "ET 200SP", "jb": "JB01"},
    }
    device_order = {"ET 200SP": {"JB01": ["TR01.XV02", "TR01.XV01"]}}
    generate_io_list(FIXTURE, out, assignments=assignments, device_order=device_order)
    wb = openpyxl.load_workbook(out, read_only=True)
    ws = wb["PLC_TAGS"]
    headers = [cell.value for cell in next(ws.iter_rows(max_row=1, values_only=False))]
    inst_col = headers.index("Instance")
    instances = [row[inst_col] for row in ws.iter_rows(min_row=2, values_only=True) if row[inst_col]]
    wb.close()
    first_xv02 = next(i for i, v in enumerate(instances) if v == "XV02")
    first_xv01 = next(i for i, v in enumerate(instances) if v == "XV01")
    assert first_xv02 < first_xv01


def test_spare_rows_appended(tmp_path):
    """Spare rows with Comment='SPARE' appended after JB devices."""
    out = tmp_path / "spares.xlsx"
    assignments = {"TR01.XV01": {"cpu": "ET 200SP", "jb": "JB01"}}
    device_order = {"ET 200SP": {"JB01": ["TR01.XV01"]}}
    spares = {"ET 200SP": {"JB01": 2}}
    n = generate_io_list(FIXTURE, out, assignments=assignments, device_order=device_order, spares=spares)
    wb = openpyxl.load_workbook(out, read_only=True)
    ws = wb["PLC_TAGS"]
    headers = [cell.value for cell in next(ws.iter_rows(max_row=1, values_only=False))]
    comment_col = headers.index("Comment")
    comments = [row[comment_col] for row in ws.iter_rows(min_row=2, values_only=True)]
    wb.close()
    assert comments.count("SPARE") == 2
    assert n == 13  # 11 signals + 2 spares


def test_csv_output():
    """CSV output has correct headers, correct row count, no JB column without assignments."""
    csv_str = generate_io_list_csv(FIXTURE)
    reader = csv.DictReader(io.StringIO(csv_str))
    rows = list(reader)
    assert "CPU" in reader.fieldnames
    assert "Tag_Name" in reader.fieldnames
    assert "Address" in reader.fieldnames
    assert "JB" not in reader.fieldnames
    assert len(rows) == 14  # 11 signals + 3 IO-type section separator rows (DI, DO, AI)
