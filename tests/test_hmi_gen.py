"""Tests for tools/hmi_gen.py — plant.json → project.json for tia-hmi."""

from pathlib import Path

import pytest

from tools.hmi_gen import generate_hmi_config

FIXTURE = Path(__file__).parent / "fixtures" / "plant_example.json"


@pytest.fixture
def config():
    return generate_hmi_config(FIXTURE)


# ---------------------------------------------------------------------------
# Top-level shape
# ---------------------------------------------------------------------------

def test_project_name(config):
    assert config["project"] == "Project_Alpha"


def test_plc_base_url_empty(config):
    assert config["plc_base_url"] == ""


def test_devices_list(config):
    assert isinstance(config["devices"], list)
    assert len(config["devices"]) == 4  # XV01, XV02, WT01, VC01


# ---------------------------------------------------------------------------
# XV01 — UDT_SS_Valve (area TR01)
# ---------------------------------------------------------------------------

@pytest.fixture
def xv01(config):
    return next(d for d in config["devices"] if d["tag"] == "XV01" and d["area"] == "TR01")


def test_xv01_udt(xv01):
    assert xv01["udt"] == "UDT_SS_Valve"


def test_xv01_path(xv01):
    assert xv01["path"] == "TR01.XV01"


def test_xv01_description(xv01):
    assert xv01["description"] == "Feed inlet butterfly valve"


def test_xv01_signal_count(xv01):
    assert len(xv01["signals"]) == 3


def test_xv01_zsl_signal(xv01):
    zsl = next(s for s in xv01["signals"] if s["field"] == "ZSL")
    assert zsl["io_type"] == "DI"
    assert zsl["data_type"] == "BOOL"
    assert '"Plant"' in zsl["plc_var"]
    assert "TR01" in zsl["plc_var"]
    assert "XV01" in zsl["plc_var"]
    assert "ZSL" in zsl["plc_var"]


def test_xv01_xy_is_do(xv01):
    xy = next(s for s in xv01["signals"] if s["field"] == "XY")
    assert xy["io_type"] == "DO"


# ---------------------------------------------------------------------------
# XV02 — UDT_DS_Valve (area TR01)
# ---------------------------------------------------------------------------

@pytest.fixture
def xv02(config):
    return next(d for d in config["devices"] if d["tag"] == "XV02")


def test_xv02_udt(xv02):
    assert xv02["udt"] == "UDT_DS_Valve"


def test_xv02_xya_field(xv02):
    xya = next(s for s in xv02["signals"] if s["field"] == "XYA")
    assert xya["io_type"] == "DO"


def test_xv02_xyb_field(xv02):
    xyb = next(s for s in xv02["signals"] if s["field"] == "XYB")
    assert xyb["io_type"] == "DO"


# ---------------------------------------------------------------------------
# VC01 — UDT_Nolvac with child XV01 (area TR02)
# ---------------------------------------------------------------------------

@pytest.fixture
def vc01(config):
    return next(d for d in config["devices"] if d["tag"] == "VC01")


def test_vc01_udt(vc01):
    assert vc01["udt"] == "UDT_Nolvac"


def test_vc01_has_child_signals(vc01):
    # Child XV01 signals should be included
    assert len(vc01["signals"]) == 3


def test_vc01_child_plc_var_contains_nesting(vc01):
    # Path must include VC01 and XV01
    for sig in vc01["signals"]:
        assert "VC01" in sig["plc_var"]
        assert "XV01" in sig["plc_var"]


# ---------------------------------------------------------------------------
# WT01 — UDT_Load_cells (area TR02)
# ---------------------------------------------------------------------------

@pytest.fixture
def wt01(config):
    return next(d for d in config["devices"] if d["tag"] == "WT01")


def test_wt01_udt(wt01):
    assert wt01["udt"] == "UDT_Load_cells"


def test_wt01_ai_signal(wt01):
    assert len(wt01["signals"]) == 1
    assert wt01["signals"][0]["io_type"] == "AI"
    assert wt01["signals"][0]["data_type"] == "INT"


# ---------------------------------------------------------------------------
# Device order preserved
# ---------------------------------------------------------------------------

def test_device_order(config):
    tags = [(d["area"], d["tag"]) for d in config["devices"]]
    assert tags.index(("TR01", "XV01")) < tags.index(("TR01", "XV02"))
    assert tags.index(("TR02", "WT01")) < tags.index(("TR02", "VC01"))
