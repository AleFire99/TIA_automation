"""Tests for pipeline/plant_model.py — load, validate, bridge functions."""

from pathlib import Path

import pytest

from pipeline.plant_model import load_plant_json, parse_plant_model, plant_model_to_rows, rows_to_plant_model
from pipeline.parse import Row

FIXTURE = Path(__file__).parent / "fixtures" / "plant_example.json"


@pytest.fixture
def plant_dict():
    return load_plant_json(FIXTURE)


# ---------------------------------------------------------------------------
# load_plant_json
# ---------------------------------------------------------------------------

def test_load_returns_dict(plant_dict):
    assert isinstance(plant_dict, dict)
    assert plant_dict["schema_version"] == "1.1.0"
    assert "project" in plant_dict


def test_load_nonexistent_raises():
    with pytest.raises(FileNotFoundError):
        load_plant_json(Path("nonexistent.json"))


# ---------------------------------------------------------------------------
# parse_plant_model
# ---------------------------------------------------------------------------

def test_parse_project_fields(plant_dict):
    m = parse_plant_model(plant_dict)
    assert m.project_name == "Project_Alpha"
    assert m.revision == "Rev B"
    assert len(m.areas) == 2


def test_parse_area(plant_dict):
    area = parse_plant_model(plant_dict).areas[0]
    assert area.name == "TR01"
    assert len(area.devices) == 2


def test_parse_device_udt(plant_dict):
    dev = parse_plant_model(plant_dict).areas[0].devices[0]
    assert dev.tag == "XV01"
    assert dev.udt == "UDT_SS_Valve"
    assert len(dev.signals) == 3


def test_parse_signal_fields(plant_dict):
    sig = parse_plant_model(plant_dict).areas[0].devices[0].signals[0]
    assert sig.tag_name == "TR01.XV01.ZSL"
    assert sig.io_type == "DI"
    assert sig.data_type == "BOOL"
    assert sig.device_type == "ZSL"
    assert sig.device_n == "01"


def test_parse_child_device(plant_dict):
    # VC01 has child XV01
    vc01 = parse_plant_model(plant_dict).areas[1].devices[1]
    assert vc01.tag == "VC01"
    assert len(vc01.child_devices) == 1
    child = vc01.child_devices[0]
    assert child.tag == "XV01"
    assert child.udt == "UDT_SS_Valve"
    assert len(child.signals) == 3


# ---------------------------------------------------------------------------
# plant_model_to_rows
# ---------------------------------------------------------------------------

def test_bridge_row_count(plant_dict):
    rows = plant_model_to_rows(plant_dict)
    # XV01: 3 sigs, XV02: 4 sigs, WT01: 1 sig, VC01.XV01: 3 sigs = 11 total
    assert len(rows) == 11


def test_bridge_row_types(plant_dict):
    rows = plant_model_to_rows(plant_dict)
    assert all(isinstance(r, Row) for r in rows)


def test_bridge_top_device_instance(plant_dict):
    rows = plant_model_to_rows(plant_dict)
    xv01_rows = [r for r in rows if r.instance == "XV01" and r.area == "TR01"]
    assert len(xv01_rows) == 3


def test_bridge_child_device_instance(plant_dict):
    rows = plant_model_to_rows(plant_dict)
    child_rows = [r for r in rows if r.instance == "VC01.XV01"]
    assert len(child_rows) == 3


def test_bridge_udt_override_propagated(plant_dict):
    rows = plant_model_to_rows(plant_dict)
    xv01_rows = [r for r in rows if r.instance == "XV01" and r.area == "TR01"]
    assert all(r.udt_override == "UDT_SS_Valve" for r in xv01_rows)


def test_bridge_cpu_empty(plant_dict):
    # cpu is not in plant.json — assigned in IO list phase
    rows = plant_model_to_rows(plant_dict)
    assert all(r.cpu == "" for r in rows)


def test_bridge_tag_table_empty(plant_dict):
    # tag_table is not in plant.json — assigned in IO list phase
    rows = plant_model_to_rows(plant_dict)
    assert all(r.tag_table == "" for r in rows)


def test_bridge_address_empty(plant_dict):
    # address is not in plant.json — assigned in IO list phase
    rows = plant_model_to_rows(plant_dict)
    assert all(r.address == "" for r in rows)


# ---------------------------------------------------------------------------
# rows_to_plant_model (round-trip)
# ---------------------------------------------------------------------------

def test_roundtrip_project_name(plant_dict):
    rows = plant_model_to_rows(plant_dict)
    result = rows_to_plant_model(rows, "Project_Alpha")
    assert result["project"]["name"] == "Project_Alpha"


def test_roundtrip_area_count(plant_dict):
    rows = plant_model_to_rows(plant_dict)
    result = rows_to_plant_model(rows, "Project_Alpha")
    areas = result["project"]["areas"]
    assert len(areas) == 2


def test_roundtrip_signal_count(plant_dict):
    rows = plant_model_to_rows(plant_dict)
    result = rows_to_plant_model(rows, "Project_Alpha")
    rows2 = plant_model_to_rows(result)
    assert len(rows2) == len(rows)


def test_roundtrip_schema_version(plant_dict):
    rows = plant_model_to_rows(plant_dict)
    result = rows_to_plant_model(rows, "Project_Alpha")
    assert result["schema_version"] == "1.1.0"
