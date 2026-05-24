"""Tests for tools/aml_check.py — per-CPU IO list vs AML hardware check."""

from pathlib import Path

import pytest

from pipeline.parse import Row
from tools.aml_check import check_io_list, CheckResult

_AML_DATA = {
    "stations": [{
        "name": "Station_1",
        "cpu": {"name": "ET 200SP", "type_name": "CPU 1512SP", "ip": "192.168.0.1"},
        "totals": {"di": 16, "do": 16, "ai": 4, "ao": 4},
    }],
    "grand_totals": {"di": 16, "do": 16, "ai": 4, "ao": 4},
}


def _row(cpu="ET 200SP", io_type="DI", instance="XV01", area="TR01"):
    return Row(
        cpu=cpu, io_type=io_type, data_type="BOOL", address="",
        instance=instance, tag_table="", tag_name=f"{area}.{instance}.SIG",
        device_type="ZSL", device_n="01", area=area, comment="", udt_override=None,
    )


def _make_rows(di=2, do=1, ai=0, ao=0, cpu="ET 200SP"):
    rows = []
    for i in range(di):
        rows.append(_row(cpu=cpu, io_type="DI", instance=f"XV{i:02d}"))
    for i in range(do):
        rows.append(_row(cpu=cpu, io_type="DO", instance=f"XV{i:02d}"))
    for i in range(ai):
        rows.append(_row(cpu=cpu, io_type="AI", instance=f"WT{i:02d}"))
    for i in range(ao):
        rows.append(_row(cpu=cpu, io_type="AO", instance=f"WT{i:02d}"))
    return rows


def test_ok_within_capacity():
    rows = _make_rows(di=2, do=1)
    result = check_io_list(rows, _AML_DATA)
    assert result.ok
    assert not result.errors


def test_over_capacity_di():
    rows = _make_rows(di=17, do=0)
    result = check_io_list(rows, _AML_DATA)
    assert not result.ok
    assert any("DI" in e and "17" in e for e in result.errors)


def test_over_capacity_do():
    rows = _make_rows(di=2, do=17)
    result = check_io_list(rows, _AML_DATA)
    assert not result.ok
    assert any("DO" in e and "17" in e for e in result.errors)


def test_cpu_not_in_aml():
    rows = _make_rows(cpu="UNKNOWN_CPU")
    result = check_io_list(rows, _AML_DATA)
    assert not result.ok
    assert any("UNKNOWN_CPU" in e for e in result.errors)


def test_unused_aml_station():
    """No rows with matching CPU -> AML station gets unused warning, no errors."""
    result = check_io_list([], _AML_DATA)
    assert result.ok
    assert any("ET 200SP" in w for w in result.warnings)


def test_unassigned_signals_warn():
    rows = _make_rows(cpu="")
    result = check_io_list(rows, _AML_DATA)
    assert any("have no CPU" in w or "unassigned" in w.lower() for w in result.warnings)


def test_exact_capacity():
    rows = _make_rows(di=16, do=16, ai=4, ao=4)
    result = check_io_list(rows, _AML_DATA)
    assert result.ok
    assert any("fully used" in i for i in result.info)


def test_case_insensitive_cpu_match():
    rows = _make_rows(cpu="et 200sp")
    result = check_io_list(rows, _AML_DATA)
    assert result.ok, f"Expected ok but got errors: {result.errors}"


def test_no_stations_in_aml():
    aml = {"stations": [], "grand_totals": {"di": 0, "do": 0, "ai": 0, "ao": 0}}
    rows = _make_rows(di=1)
    result = check_io_list(rows, aml)
    assert any("station" in w.lower() for w in result.warnings)


def test_to_dict_structure():
    rows = _make_rows(di=1)
    result = check_io_list(rows, _AML_DATA)
    d = result.to_dict()
    assert set(d.keys()) >= {"ok", "errors", "warnings", "info", "error_count", "warning_count"}


def test_two_cpus_one_ok_one_over():
    aml = {
        "stations": [
            {
                "name": "S1",
                "cpu": {"name": "CPU_A"},
                "totals": {"di": 4, "do": 4, "ai": 0, "ao": 0},
            },
            {
                "name": "S2",
                "cpu": {"name": "CPU_B"},
                "totals": {"di": 4, "do": 4, "ai": 0, "ao": 0},
            },
        ],
        "grand_totals": {"di": 8, "do": 8, "ai": 0, "ao": 0},
    }
    rows = _make_rows(di=2, do=1, cpu="CPU_A") + _make_rows(di=5, do=1, cpu="CPU_B")
    result = check_io_list(rows, aml)
    assert not result.ok
    assert any("CPU_B" in e and "DI" in e for e in result.errors)
    assert not any("CPU_A" in e for e in result.errors)
