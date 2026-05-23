"""Tests for tools/aml_check.py — global capacity check (no per-CPU matching)."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from tools.aml_check import check, CheckResult, _count_io_global
from pipeline.plant_model import load_plant_json

FIXTURE = Path(__file__).parent / "fixtures" / "plant_example.json"

# plant_example totals: DI=6, DO=4, AI=1, AO=0

_AML_SPARE = {
    "stations": [
        {
            "name": "Station_1",
            "device_type": "ET200SP",
            "cpu": {"name": "ET 200SP", "type_name": "CPU 1512", "order_number": "...", "ip": "192.168.0.1"},
            "modules": [],
            "totals": {"di": 10, "do": 8, "ai": 4, "ao": 2},
        }
    ],
    "grand_totals": {"di": 10, "do": 8, "ai": 4, "ao": 2},
    "plc_device": "ET 200SP",
}

_AML_EXACT = {
    "stations": [
        {
            "name": "Station_1",
            "device_type": "ET200SP",
            "cpu": {"name": "ET 200SP", "type_name": "CPU 1512", "order_number": "...", "ip": ""},
            "modules": [],
            "totals": {"di": 6, "do": 4, "ai": 1, "ao": 0},
        }
    ],
    "grand_totals": {"di": 6, "do": 4, "ai": 1, "ao": 0},
    "plc_device": "ET 200SP",
}

_AML_SHORT = {
    "stations": [
        {
            "name": "Station_1",
            "device_type": "ET200SP",
            "cpu": {"name": "ET 200SP", "type_name": "CPU", "order_number": "...", "ip": ""},
            "modules": [],
            "totals": {"di": 2, "do": 1, "ai": 0, "ao": 0},
        }
    ],
    "grand_totals": {"di": 2, "do": 1, "ai": 0, "ao": 0},
    "plc_device": "ET 200SP",
}

_AML_TWO_STATIONS = {
    "stations": [
        {
            "name": "Station_1",
            "device_type": "ET200SP",
            "cpu": {"name": "CPU_A", "type_name": "CPU 1512", "order_number": "...", "ip": "192.168.0.1"},
            "modules": [],
            "totals": {"di": 4, "do": 2, "ai": 1, "ao": 0},
        },
        {
            "name": "Station_2",
            "device_type": "ET200SP",
            "cpu": {"name": "CPU_B", "type_name": "CPU 1512", "order_number": "...", "ip": "192.168.0.2"},
            "modules": [],
            "totals": {"di": 4, "do": 4, "ai": 2, "ao": 2},
        },
    ],
    "grand_totals": {"di": 8, "do": 6, "ai": 3, "ao": 2},
    "plc_device": "ET 200SP",
}

_AML_EMPTY = {
    "stations": [],
    "grand_totals": {"di": 0, "do": 0, "ai": 0, "ao": 0},
    "plc_device": "",
}


def _run_check(aml_data: dict) -> CheckResult:
    with patch("tools.aml_check.parse_aml", return_value=aml_data):
        return check(FIXTURE, Path("fake.aml"))


def test_ok_with_spare_channels():
    result = _run_check(_AML_SPARE)
    assert result.ok
    assert not result.errors


def test_ok_exact_capacity():
    result = _run_check(_AML_EXACT)
    assert result.ok
    assert not result.errors


def test_error_insufficient_di():
    result = _run_check(_AML_SHORT)
    assert not result.ok
    di_errors = [e for e in result.errors if "DI" in e]
    assert di_errors


def test_error_insufficient_do():
    result = _run_check(_AML_SHORT)
    assert not result.ok
    do_errors = [e for e in result.errors if "DO" in e]
    assert do_errors


def test_ok_two_stations_combined():
    # Two stations together have enough capacity — global check passes
    result = _run_check(_AML_TWO_STATIONS)
    assert result.ok
    assert not result.errors


def test_warning_empty_aml():
    result = _run_check(_AML_EMPTY)
    assert not result.ok  # plant has signals, AML has 0 capacity
    assert any("station" in w.lower() for w in result.warnings)


def test_count_io_global():
    plant = load_plant_json(FIXTURE)
    counts = _count_io_global(plant)
    # TR01: XV01(DI:2, DO:1) + XV02(DI:2, DO:2) = DI:4 DO:3
    # TR02: WT01(AI:1) + VC01.XV01(DI:2, DO:1) = DI:2 AI:1 DO:1
    # Total: DI=6, DO=4, AI=1, AO=0
    assert counts["di"] == 6
    assert counts["do"] == 4
    assert counts["ai"] == 1
    assert counts["ao"] == 0


def test_to_dict_structure():
    result = _run_check(_AML_SPARE)
    d = result.to_dict()
    assert "ok" in d
    assert "errors" in d
    assert "warnings" in d
    assert "info" in d
