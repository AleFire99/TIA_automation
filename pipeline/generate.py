"""
Generate TIA Portal source files from an Excel IO list.

Outputs under generated/<project>/PLC_1/Program blocks/ (SimaticSD format):
  Plant.s7dcl              GlobalDB — area structs typed by library UDTs
  HMI.s7dcl                GlobalDB — ack + manual_mode per device
  1 - Mapping/
    FC_IO_Map.s7dcl        Tag <-> Plant signal wiring
    FC_FB_Calls.s7dcl      FB instance calls with VAR_IN_OUT param
    FC_HMI_Wiring.s7dcl    HMI.CMD -> Plant per device
    Instances/<Area>/
      DB_<Area>.<Device>.s7dcl    Instance DB for controlling FB
  2 - Simulation/
    FC_Simulation.s7dcl    Sim FB calls
    Instances/<Area>/
      DB_<Area>.<Device>_SIM.s7dcl  Instance DB for sim FB

Usage:
    uv run python automation/io_pipeline/generate_sources.py --project my_project
    uv run python automation/io_pipeline/generate_sources.py --project my_project --eio io_lists/my_project.xlsx
    uv run python automation/io_pipeline/generate_sources.py --project my_project --cpu "ET 200SP"
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

import config as cfg
from pipeline.parse import Row, read_io_list
from pipeline.resolve import (
    FbInfo,
    UdtInfo,
    build_plant_path,
    build_sig_lookup,
    detect_device_udts,
    load_fbs,
    load_udts,
)

_TEMPLATES_DIR = _ROOT / "templates"


def _jinja_env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(_TEMPLATES_DIR)),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )


# ---------------------------------------------------------------------------
# DB_Plant
# ---------------------------------------------------------------------------

def _render_db_plant(
    top_udt_map: dict[tuple[str, str, str], str],
    cpu: str,
) -> str:
    env = _jinja_env()
    areas: dict[str, dict[str, str]] = {}
    for (c, area, dev), udt in top_udt_map.items():
        if c == cpu:
            areas.setdefault(area, {})[dev] = udt

    areas_with_devices = [
        {"name": area, "devices": [{"dev": d, "udt": areas[area][d]} for d in sorted(areas[area])]}
        for area in sorted(a for a in areas if a)
    ]
    root_devices = [
        {"dev": d, "udt": areas[""][d]} for d in sorted(areas.get("", {}))
    ]
    return env.get_template("db_plant.j2").render(
        areas_with_devices=areas_with_devices,
        root_devices=root_devices,
    )


# ---------------------------------------------------------------------------
# DB_HMI
# ---------------------------------------------------------------------------

def _render_db_hmi() -> str:
    return _jinja_env().get_template("db_hmi.j2").render()


# ---------------------------------------------------------------------------
# FC_IO_Map
# ---------------------------------------------------------------------------

def _render_fc_io_map(
    rows: list[Row],
    cpu: str,
    top_udt_map: dict[tuple[str, str, str], str],
    udts: dict[str, UdtInfo],
) -> str:
    env = _jinja_env()
    di_by_area: dict[str, list[str]] = {}
    do_by_area: dict[str, list[str]] = {}

    for r in rows:
        if r.cpu != cpu or not r.instance:
            continue
        plant = build_plant_path(r, top_udt_map, udts)
        if plant is None:
            continue
        tag = f'"{r.tag_name}"'
        suffix = f"  // {r.comment}" if r.comment else ""
        label = r.area or "No_Area"
        if r.io_type in ("DI", "AI"):
            di_by_area.setdefault(label, []).append(f"{plant} := {tag};{suffix}")
        elif r.io_type in ("DO", "AO"):
            do_by_area.setdefault(label, []).append(f"{tag} := {plant};{suffix}")

    return env.get_template("fc_io_map.j2").render(
        di_by_area=dict(sorted(di_by_area.items())),
        do_by_area=dict(sorted(do_by_area.items())),
    )


# ---------------------------------------------------------------------------
# FC_FB_Calls
# ---------------------------------------------------------------------------

def _instance_db_name(area: str, dev: str, fb: FbInfo, multi: bool) -> str:
    """DB name for one ctrl FB's instance data. Suffixed with the FB name only
    when a UDT has more than one controlling FB (e.g. Load_cells), so the
    common single-FB case keeps its existing unsuffixed naming."""
    base = f"DB_{area}.{dev}" if area else f"DB_{dev}"
    return f"{base}_{fb.name}" if multi else base


def _render_fc_fb_calls(
    top_udt_map: dict[tuple[str, str, str], str],
    cpu: str,
    ctrl_fbs: dict[str, list[FbInfo]],
    udts: dict[str, UdtInfo],
) -> str:
    env = _jinja_env()
    area_map: dict[str, list[dict]] = {}
    root_devices: list[dict] = []

    for (c, area, dev), udt in sorted(top_udt_map.items()):
        if c != cpu:
            continue
        fbs = ctrl_fbs.get(udt)
        if not fbs:
            print(f"  [WARN] No controlling FB for UDT '{udt}' ({dev}) — skipped in FB_Calls")
            continue
        plant = f'"Plant".{area}.{dev}' if area else f'"Plant".{dev}'
        multi = len(fbs) > 1
        lines = [
            f'"{_instance_db_name(area, dev, fb, multi)}"({fb.param_name} := {plant});'
            for fb in fbs
        ]
        udt_info = udts.get(udt)
        if udt_info:
            if udt_info.cmd_ack:
                lines.append(f'{plant}.CMD.ack         := "HMI".ack;')
            if udt_info.cmd_manual_mode:
                lines.append(f'{plant}.CMD.manual_mode := "HMI".manual_mode;')
        if area:
            area_map.setdefault(area, []).append({"label": dev, "lines": lines})
        else:
            root_devices.append({"label": dev, "lines": lines})

    areas = [{"label": a, "devices": area_map[a]} for a in sorted(area_map)]
    return env.get_template("fc_fb_calls.j2").render(areas=areas, root_devices=root_devices)



# ---------------------------------------------------------------------------
# FC_Simulation
# ---------------------------------------------------------------------------

def _render_fc_simulation(
    top_udt_map: dict[tuple[str, str, str], str],
    cpu: str,
    sim_fbs: dict[str, FbInfo],
) -> str:
    env = _jinja_env()
    area_lines: dict[str, list[str]] = {}

    for (c, area, dev), udt in sorted(top_udt_map.items()):
        if c != cpu or udt not in sim_fbs:
            continue
        fb = sim_fbs[udt]
        db_name = f"DB_{area}.{dev}_SIM" if area else f"DB_{dev}_SIM"
        plant = f'"Plant".{area}.{dev}' if area else f'"Plant".{dev}'
        area_lines.setdefault(area, []).append(
            f'"{db_name}"({fb.param_name} := {plant});'
        )

    regions = [
        {"label": area or "No_Area", "lines": area_lines[area]}
        for area in sorted(area_lines)
    ]
    return env.get_template("fc_simulation.j2").render(regions=regions)


# ---------------------------------------------------------------------------
# Main OB
# ---------------------------------------------------------------------------

def _render_ob_main(extra_regions: list[dict] | None = None) -> str:
    env = _jinja_env()
    return env.get_template("ob_main.j2").render(extra_regions=extra_regions or [])


# ---------------------------------------------------------------------------
# Instance DBs
# ---------------------------------------------------------------------------

def _render_instance_db(db_name: str, fb_name: str) -> str:
    env = _jinja_env()
    return env.get_template("instance_db.j2").render(db_name=db_name, fb_name=fb_name)


# ---------------------------------------------------------------------------
# Stage all files for one CPU
# ---------------------------------------------------------------------------

def stage_cpu(
    out_blocks: Path,
    top_udt_map: dict[tuple[str, str, str], str],
    rows: list[Row],
    cpu: str,
    udts: dict[str, UdtInfo],
    ctrl_fbs: dict[str, list[FbInfo]],
    sim_fbs: dict[str, FbInfo],
) -> None:
    out_blocks.mkdir(parents=True, exist_ok=True)

    # Main OB1
    (out_blocks / "Main.s7dcl").write_text(
        _render_ob_main(), encoding="utf-8"
    )
    print(f"  Main.s7dcl")

    # Plant (GlobalDB)
    (out_blocks / "Plant.s7dcl").write_text(
        _render_db_plant(top_udt_map, cpu), encoding="utf-8"
    )
    print(f"  Plant.s7dcl")

    # HMI (GlobalDB)
    (out_blocks / "HMI.s7dcl").write_text(
        _render_db_hmi(), encoding="utf-8"
    )
    print(f"  HMI.s7dcl")

    # 1 - Mapping/
    mapping = out_blocks / "1 - Mapping"
    mapping.mkdir(exist_ok=True)

    (mapping / "IO_Map.s7dcl").write_text(
        _render_fc_io_map(rows, cpu, top_udt_map, udts), encoding="utf-8"
    )
    print(f"  1 - Mapping/IO_Map.s7dcl")

    (mapping / "FB_Calls.s7dcl").write_text(
        _render_fc_fb_calls(top_udt_map, cpu, ctrl_fbs, udts), encoding="utf-8"
    )
    print(f"  1 - Mapping/FB_Calls.s7dcl")

    # 1 - Mapping/Instances/<Area>/<Device>.db (one instance DB per ctrl FB)
    for (c, area, dev), udt in sorted(top_udt_map.items()):
        if c != cpu or udt not in ctrl_fbs:
            continue
        fbs = ctrl_fbs[udt]
        multi = len(fbs) > 1
        folder = mapping / "Instances" / (area or "")
        folder.mkdir(parents=True, exist_ok=True)
        for fb in fbs:
            db_name = _instance_db_name(area, dev, fb, multi)
            fname = f"{db_name}.s7dcl"
            (folder / fname).write_text(
                _render_instance_db(db_name, fb.name), encoding="utf-8"
            )
            label = f"1 - Mapping/Instances/{area}/{fname}" if area else f"1 - Mapping/Instances/{fname}"
            print(f"  {label}")

    # 2 - Simulation/
    sim_dir = out_blocks / "2 - Simulation"
    sim_dir.mkdir(exist_ok=True)

    (sim_dir / "Simulation.s7dcl").write_text(
        _render_fc_simulation(top_udt_map, cpu, sim_fbs), encoding="utf-8"
    )
    print(f"  2 - Simulation/Simulation.s7dcl")

    for (c, area, dev), udt in sorted(top_udt_map.items()):
        if c != cpu or udt not in sim_fbs:
            continue
        folder = sim_dir / "Instances" / (area or "")
        folder.mkdir(parents=True, exist_ok=True)
        db_name = f"DB_{area}.{dev}_SIM" if area else f"DB_{dev}_SIM"
        fname = f"{db_name}.s7dcl"
        (folder / fname).write_text(
            _render_instance_db(db_name, sim_fbs[udt].name), encoding="utf-8"
        )
        label = f"2 - Simulation/Instances/{area}/{fname}" if area else f"2 - Simulation/Instances/{fname}"
        print(f"  {label}")


# ---------------------------------------------------------------------------
# Public API for programmatic use (e.g. pipeline.py)
# ---------------------------------------------------------------------------

def generate_all(
    rows: list[Row],
    top_udt_map: dict[tuple[str, str, str], str],
    udts: dict[str, UdtInfo],
    ctrl_fbs: dict[str, list[FbInfo]],
    sim_fbs: dict[str, FbInfo],
    out_dir: Path,
) -> list[str]:
    """Generate all source files (blocks + tag tables) for all CPUs.

    Returns list of written file paths relative to out_dir.
    """
    from pipeline.generate_tag_tables import validate, stage_tag_tables

    cpus = sorted({r.cpu for r in rows if r.instance})
    out_blocks = out_dir / "PLC_1" / "Program blocks"
    if out_blocks.exists():
        shutil.rmtree(out_blocks)
    for cpu in cpus:
        stage_cpu(out_blocks, top_udt_map, rows, cpu, udts, ctrl_fbs, sim_fbs)

    _, _, skip_tags = validate(rows)
    out_tags = out_dir / "PLC_1" / "PLC tags"
    stage_tag_tables(rows, skip_tags, out_tags)

    return [
        str(f.relative_to(out_dir))
        for f in out_dir.rglob("*")
        if f.is_file()
    ]


def generate_from_plant(plant: dict, out_dir: Path, cpu_name: str = "PLC_1") -> list[str]:
    """
    Generate all TIA Portal source files from a plant.json dict.

    plant.json carries no CPU assignment (that lives in the IO list).
    Assigns all signals to cpu_name as a placeholder. For real per-CPU
    distribution, complete the IO list first, then use the xlsx pipeline.

    Args:
        plant:    Parsed plant.json dict (already validated)
        out_dir:  Output directory (same semantics as generate_all out_dir)
        cpu_name: Placeholder CPU name for all signals (default "PLC_1")

    Returns:
        List of generated file paths relative to out_dir.
    """
    from dataclasses import replace
    from pipeline.plant_model import plant_model_to_rows
    from pipeline.resolve import load_udts, load_fbs, build_sig_lookup, detect_device_udts

    rows_raw = plant_model_to_rows(plant)
    # Assign placeholder CPU — plant.json has no CPU info (lives in IO list)
    rows = [replace(r, cpu=cpu_name) for r in rows_raw]

    udts = load_udts()
    ctrl_fbs, sim_fbs = load_fbs()
    sig_lookup = build_sig_lookup(udts)
    top_udt_map = detect_device_udts(rows, udts, sig_lookup)
    return generate_all(rows, top_udt_map, udts, ctrl_fbs, sim_fbs, out_dir)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate TIA Portal source files from IO list"
    )
    parser.add_argument("--project", required=True, help="Project name (output under generated/<project>/)")
    parser.add_argument(
        "--eio",
        default=str(cfg.DEFAULT_EIO_PATH),
        help="Path to IO list xlsx (default: io_lists/template_io_list.xlsx)",
    )
    parser.add_argument("--cpu", default=None, help="Process only this CPU")
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Delete existing generated/<project>/PLC_1/Program blocks/ before generating",
    )
    args = parser.parse_args()

    eio_path = Path(args.eio)
    if not eio_path.exists():
        sys.exit(f"IO list not found: {eio_path}")

    print("Loading library manifest...")
    udts = load_udts()
    sig_lookup = build_sig_lookup(udts)
    ctrl_fbs, sim_fbs = load_fbs()
    print(f"  {len(udts)} UDTs, {len(ctrl_fbs)} ctrl FBs, {len(sim_fbs)} sim FBs")

    print(f"Reading IO list: {eio_path}")
    rows = read_io_list(eio_path)
    mapped = [r for r in rows if r.instance]
    print(f"  {len(rows)} rows total, {len(mapped)} mapped")

    if not mapped:
        print("No mapped devices — nothing to generate.")
        return

    print("\nDetecting device UDTs...")
    top_udt_map = detect_device_udts(mapped, udts, sig_lookup)
    for (cpu, area, dev), udt in sorted(top_udt_map.items()):
        label = f"{area}.{dev}" if area else dev
        print(f"  [{cpu}] {label} -> {udt}")

    cpus = sorted({r.cpu for r in mapped})
    if args.cpu:
        if args.cpu not in cpus:
            sys.exit(f"CPU '{args.cpu}' not in IO list. Found: {cpus}")
        cpus = [args.cpu]

    for cpu in cpus:
        out_blocks = cfg.GENERATED_DIR / args.project / "PLC_1" / "Program blocks"
        if args.clean and out_blocks.exists():
            shutil.rmtree(out_blocks)
            print(f"\nCleaned: {out_blocks.relative_to(cfg.ROOT)}")

        print(f"\nCPU: {cpu}")
        stage_cpu(out_blocks, top_udt_map, rows, cpu, udts, ctrl_fbs, sim_fbs)

    print("\nDone.")
    print(f"Output: {cfg.GENERATED_DIR / args.project / 'PLC_1'}")


if __name__ == "__main__":
    main()
