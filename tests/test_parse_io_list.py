"""Unit tests for parse_io_list — xlsx and csv readers."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from pipeline.parse import Row, read_io_list, _read_csv, _read_xlsx

_FIXTURES = Path(__file__).parent / "fixtures"
_IO_LISTS = Path(__file__).resolve().parent.parent / "io_lists"


# ── helpers ────────────────────────────────────────────────────────────────

def _csv_file(tmp_path: Path, content: str) -> Path:
    p = tmp_path / "test.csv"
    p.write_text(textwrap.dedent(content), encoding="utf-8")
    return p


# ── fixture: basic.csv ─────────────────────────────────────────────────────

def test_csv_basic_row_count():
    rows = read_io_list(_FIXTURES / "basic.csv")
    assert len(rows) == 4


def test_csv_basic_fields():
    rows = read_io_list(_FIXTURES / "basic.csv")
    r = rows[0]
    assert r.cpu == "ET 200SP"
    assert r.tag_name == "XV01.ZSL"
    assert r.io_type == "DI"
    assert r.data_type == "BOOL"
    assert r.address == "%I0.0"


def test_csv_basic_no_udt_override():
    rows = read_io_list(_FIXTURES / "basic.csv")
    assert all(r.udt_override is None for r in rows)


def test_csv_basic_instance():
    rows = read_io_list(_FIXTURES / "basic.csv")
    assert rows[0].instance == "XV01"


# ── fixture: udt_override.csv ──────────────────────────────────────────────

def test_csv_udt_override_extracted():
    rows = read_io_list(_FIXTURES / "udt_override.csv")
    ds_rows = [r for r in rows if "XV01" in r.instance]
    assert all(r.udt_override == "UDT_DS_Valve" for r in ds_rows)
    ss_rows = [r for r in rows if "XV02" in r.instance]
    assert all(r.udt_override == "UDT_SS_Valve" for r in ss_rows)


def test_csv_udt_override_instance_stripped():
    rows = read_io_list(_FIXTURES / "udt_override.csv")
    ds_rows = [r for r in rows if r.udt_override == "UDT_DS_Valve"]
    assert all(r.instance == "XV01" for r in ds_rows)


def test_csv_empty_instance_no_override():
    rows = read_io_list(_FIXTURES / "udt_override.csv")
    empty = [r for r in rows if not r.instance]
    assert all(r.udt_override is None for r in empty)


# ── fixture: multiarea.csv ─────────────────────────────────────────────────

def test_csv_multiarea_two_cpus():
    rows = read_io_list(_FIXTURES / "multiarea.csv")
    cpus = {r.cpu for r in rows}
    assert cpus == {"ET 200SP", "CPU2"}


def test_csv_multiarea_area_field():
    rows = read_io_list(_FIXTURES / "multiarea.csv")
    areas = {r.area for r in rows if r.cpu == "ET 200SP"}
    assert "TR01" in areas
    assert "TR02" in areas


def test_csv_multiarea_dot_qualified_instance():
    rows = read_io_list(_FIXTURES / "multiarea.csv")
    tr01_rows = [r for r in rows if r.area == "TR01"]
    assert all(r.instance.startswith("TR01.") for r in tr01_rows)


def test_csv_multiarea_analog_types():
    rows = read_io_list(_FIXTURES / "multiarea.csv")
    ai_rows = [r for r in rows if r.io_type == "AI"]
    assert len(ai_rows) == 1
    assert ai_rows[0].data_type == "INT"


# ── fixture: missing_cols.csv ──────────────────────────────────────────────

def test_csv_missing_cols_raises():
    with pytest.raises(ValueError, match="Missing columns"):
        read_io_list(_FIXTURES / "missing_cols.csv")


def test_csv_missing_cols_lists_them():
    with pytest.raises(ValueError) as exc:
        read_io_list(_FIXTURES / "missing_cols.csv")
    msg = str(exc.value)
    assert "Data_Type" in msg
    assert "IO_Type" in msg


# ── inline CSVs via tmp_path ───────────────────────────────────────────────

def test_csv_empty_cpu_skipped(tmp_path):
    f = _csv_file(tmp_path, """\
        CPU,Tag_Name,Tag_Table,IO_Type,Data_Type,Address
        ET 200SP,TAG1,Table1,DI,Bool,%I0.0
        ,SKIP_ME,Table1,DI,Bool,%I0.1
        ET 200SP,TAG2,Table1,DO,Bool,%Q0.0
    """)
    rows = read_io_list(f)
    assert len(rows) == 2
    assert all(r.cpu == "ET 200SP" for r in rows)


def test_csv_io_type_uppercased(tmp_path):
    f = _csv_file(tmp_path, """\
        CPU,Tag_Name,Tag_Table,IO_Type,Data_Type,Address
        ET 200SP,TAG1,Table1,di,bool,%I0.0
    """)
    rows = read_io_list(f)
    assert rows[0].io_type == "DI"
    assert rows[0].data_type == "BOOL"


def test_csv_semicolon_delimiter(tmp_path):
    p = tmp_path / "semi.csv"
    p.write_text(
        "CPU;Tag_Name;Tag_Table;IO_Type;Data_Type;Address\n"
        "ET 200SP;TAG1;Table1;DI;Bool;%I0.0\n",
        encoding="utf-8",
    )
    rows = read_io_list(p)
    assert len(rows) == 1
    assert rows[0].tag_name == "TAG1"


def test_csv_bom_utf8(tmp_path):
    p = tmp_path / "bom.csv"
    p.write_bytes(
        b"\xef\xbb\xbf"  # UTF-8 BOM
        b"CPU,Tag_Name,Tag_Table,IO_Type,Data_Type,Address\r\n"
        b"ET 200SP,TAG1,Table1,DI,Bool,%I0.0\r\n"
    )
    rows = read_io_list(p)
    assert len(rows) == 1
    assert rows[0].cpu == "ET 200SP"


# ── dispatcher ────────────────────────────────────────────────────────────

def test_dispatcher_csv_extension():
    rows = read_io_list(_FIXTURES / "basic.csv")
    assert isinstance(rows, list)
    assert all(isinstance(r, Row) for r in rows)


def test_dispatcher_unknown_extension(tmp_path):
    f = tmp_path / "data.txt"
    f.write_text("anything")
    with pytest.raises(ValueError, match="Unsupported file type"):
        read_io_list(f)


def test_dispatcher_xlsx_extension():
    """Smoke test — template xlsx must exist and be parseable (may have 0 data rows)."""
    xlsx = _IO_LISTS / "template_io_list.xlsx"
    if not xlsx.exists():
        pytest.skip("template_io_list.xlsx not found")
    rows = read_io_list(xlsx)
    assert isinstance(rows, list)


# ── example_project.csv (integration smoke) ───────────────────────────────

def test_example_project_csv_loads():
    p = _IO_LISTS / "example_project.csv"
    rows = read_io_list(p)
    assert len(rows) >= 20


def test_example_project_csv_two_cpus():
    p = _IO_LISTS / "example_project.csv"
    rows = read_io_list(p)
    cpus = {r.cpu for r in rows}
    assert "ET 200SP" in cpus
    assert "CPU2" in cpus


def test_example_project_csv_udt_override_present():
    p = _IO_LISTS / "example_project.csv"
    rows = read_io_list(p)
    overrides = [r for r in rows if r.udt_override]
    assert len(overrides) > 0
    assert overrides[0].udt_override == "UDT_DS_Valve"


def test_example_project_csv_all_io_types():
    p = _IO_LISTS / "example_project.csv"
    rows = read_io_list(p)
    types = {r.io_type for r in rows}
    assert types >= {"DI", "DO", "AI", "AO"}
