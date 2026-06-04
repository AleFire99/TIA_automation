"""Tests for pipeline/render_docs.py."""

from pathlib import Path

import pytest

from pipeline.plant_model import load_plant_json
from pipeline.render_docs import render_document

FIXTURE = Path(__file__).parent / "fixtures" / "plant_example.json"
SPEC_TEMPLATE = Path(__file__).parent.parent / "doc_templates" / "spec.yaml"
NETWORK_TEMPLATE = Path(__file__).parent.parent / "doc_templates" / "network.yaml"
EMPTY_MANIFEST = {"manifest_version": "0.0.0", "udts": {}, "fbs": {}}


@pytest.fixture
def plant():
    return load_plant_json(FIXTURE)


def test_spec_renders(plant, tmp_path):
    out = tmp_path / "spec.md"
    render_document(SPEC_TEMPLATE, plant, EMPTY_MANIFEST, out)
    assert out.exists()
    content = out.read_text(encoding="utf-8")
    assert "Project_Alpha" in content
    assert "TR01" in content


def test_spec_has_device_table(plant, tmp_path):
    out = tmp_path / "spec.md"
    render_document(SPEC_TEMPLATE, plant, EMPTY_MANIFEST, out)
    content = out.read_text(encoding="utf-8")
    assert "XV01" in content
    assert "UDT_SS_Valve" in content


def test_spec_has_appendix(plant, tmp_path):
    out = tmp_path / "spec.md"
    render_document(SPEC_TEMPLATE, plant, EMPTY_MANIFEST, out)
    content = out.read_text(encoding="utf-8")
    # Instrument appendixes with full Italian subsections
    assert "Appendice A" in content
    assert "Segnali di Controllo" in content
    assert "Allarmi" in content


def test_network_renders(plant, tmp_path):
    out = tmp_path / "network.md"
    render_document(NETWORK_TEMPLATE, plant, EMPTY_MANIFEST, out)
    assert out.exists()
    content = out.read_text(encoding="utf-8")
    assert "TR01" in content
    assert "TR02" in content


def test_network_io_counts(plant, tmp_path):
    out = tmp_path / "network.md"
    render_document(NETWORK_TEMPLATE, plant, EMPTY_MANIFEST, out)
    content = out.read_text(encoding="utf-8")
    # Total IOs = 11 signals
    assert "11" in content


def test_revision_in_header(plant, tmp_path):
    out = tmp_path / "spec.md"
    render_document(SPEC_TEMPLATE, plant, EMPTY_MANIFEST, out)
    content = out.read_text(encoding="utf-8")
    assert "Rev B" in content
