"""In-memory session state — single-user local tool, no persistence needed."""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class DeviceEntry:
    idx: int
    path: str          # e.g. TR01.XV01
    tag: str           # e.g. XV01
    area: str          # e.g. TR01 ("" = root area)
    udt: str           # e.g. UDT_SS_Valve
    sigs: int
    status: str        # Resolved | Ambiguous | Unresolved
    description: str = ""


@dataclass
class PipelineConfig:
    project_name: str = ""
    output_dir: str = ""              # parent folder for new TIA Portal project
    dry_run: bool = False
    copy_lib_types: bool = True
    import_lib_blocks: bool = False


@dataclass
class Session:
    # New primary input — plant.json
    plant_path: Optional[Path] = None
    plant_model: Optional[dict] = None  # parsed plant.json dict

    # Legacy xlsx/csv input (still supported)
    xlsx_path: Optional[Path] = None

    aml_path: Optional[Path] = None
    plc_device: Optional[str] = None  # detected from AML
    aml_stations: Optional[list] = None  # raw station list from AML
    parsed_rows: list = field(default_factory=list)
    devices: list[DeviceEntry] = field(default_factory=list)
    config: PipelineConfig = field(default_factory=PipelineConfig)

    # IO List Designer state
    io_assignments: dict = field(default_factory=dict)   # {device_path: {cpu, jb}}
    jb_config: dict = field(default_factory=dict)        # {cpu_name: [jb_names]}
    io_device_order: dict = field(default_factory=dict)  # {cpu: {jb: [device_paths]}}
    io_spares: dict = field(default_factory=dict)        # {cpu: {jb: N}}
    io_cpu_list: list = field(default_factory=list)      # [{name, model, ip}] engineer-defined
    io_addresses: dict = field(default_factory=dict)     # {tag_name: "%I0.0"} engineer-assigned


# Module-level singleton — replaced on new upload
session = Session()
