"""Pipeline execution route — SSE stream of step events + log lines."""
from __future__ import annotations

import asyncio
import json
import re as _re
import sys
import time
from pathlib import Path

from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import config as cfg
from app.state import session

router = APIRouter(tags=["pipeline"])

# Single-worker executor: all TIA Portal COM calls MUST run in the same OS thread.
# COM STA objects (siemens_tia_scripting) created in one thread cannot be used from another.
_TIA_EXEC = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tia")

STEPS = [
    ("parse",    "Parse IO list"),
    ("resolve",  "Resolve devices"),
    ("generate", "Generate source files"),
    ("create",   "Create TIA project"),
    ("tags",     "Import tag tables"),
    ("libcopy",  "Copy library types"),
    ("prodiag",  "Create 3 - Alarms folder"),
    ("blocks",   "Import blocks"),
    ("move",     "Reorganise block folders"),
    ("compile",  "Compile PLC software"),
]


def _event(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


@router.post("/pipeline/run")
async def run_pipeline():
    """Start full pipeline. Streams SSE events:
       {type: step_start, key, label}
       {type: log, level, text}
       {type: step_done, key, elapsed}
       {type: step_error, key, elapsed}
       {type: done, results}
       {type: error, message}
    """

    async def generate():
        try:
            yield _event({"type": "started"})

            if not session.parsed_rows or not session.aml_path:
                yield _event({"type": "error", "message": "IO list not loaded or AML not uploaded"})
                return

            unresolved = [d for d in session.devices if d.status != "Resolved"]
            if unresolved:
                yield _event({
                    "type": "error",
                    "message": f"{len(unresolved)} device(s) still unresolved"
                })
                return

            cfg_s = session.config
            project_name = cfg_s.project_name or "project"

            # ── Step: Parse ───────────────────────────────────────────────────
            yield _event({"type": "step_start", "key": "parse", "label": "Parse IO list"})
            t0 = time.monotonic()
            rows = session.parsed_rows
            src = session.xlsx_path.name if session.xlsx_path else "session"
            yield _event({"type": "log", "level": "INFO",
                          "text": f"Loaded {len(rows)} IO rows from {src}"})
            await asyncio.sleep(0)
            yield _event({"type": "step_done", "key": "parse",
                          "elapsed": f"{time.monotonic()-t0:.1f}s"})

            # ── Step: Resolve ─────────────────────────────────────────────────
            yield _event({"type": "step_start", "key": "resolve", "label": "Resolve devices"})
            t0 = time.monotonic()
            yield _event({"type": "log", "level": "INFO",
                          "text": f"Resolved {len(session.devices)} device instances"})
            await asyncio.sleep(0)
            yield _event({"type": "step_done", "key": "resolve",
                          "elapsed": f"{time.monotonic()-t0:.1f}s"})

            # ── Step: Generate sources ─────────────────────────────────────────
            yield _event({"type": "step_start", "key": "generate", "label": "Generate source files"})
            t0 = time.monotonic()
            files_written = await _run_generate(project_name, rows)
            for msg in files_written:
                yield _event({"type": "log", **msg})
            yield _event({"type": "step_done", "key": "generate",
                          "elapsed": f"{time.monotonic()-t0:.1f}s"})

            if cfg_s.dry_run:
                yield _event({"type": "log", "level": "INFO",
                              "text": "Dry run — skipping TIA Portal steps"})
                yield _event({"type": "done", "results": _results_summary()})
                return

            # ── Step: Create TIA project ──────────────────────────────────────
            tia_dir = cfg_s.output_dir.strip()
            if not tia_dir:
                yield _event({"type": "error",
                              "message": "TIA project folder not set — configure it before running"})
                return

            yield _event({"type": "step_start", "key": "create", "label": "Create TIA project"})
            t0 = time.monotonic()
            try:
                loop = asyncio.get_event_loop()
                portal, plc, project, create_logs = await loop.run_in_executor(
                    _TIA_EXEC, lambda: _create_project(project_name, tia_dir)
                )
                for msg in create_logs:
                    yield _event({"type": "log", **msg})
                yield _event({"type": "step_done", "key": "create",
                              "elapsed": f"{time.monotonic()-t0:.1f}s"})
            except Exception as exc:
                yield _event({"type": "log", "level": "ERROR", "text": str(exc)})
                yield _event({"type": "step_error", "key": "create",
                              "elapsed": f"{time.monotonic()-t0:.1f}s"})
                yield _event({"type": "done", "results": _results_summary(error=str(exc))})
                return

            # ── Steps: TIA Portal (shared portal/plc/project) ─────────────────
            tia_steps = [
                ("tags",     "Import tag tables",        _step_import_tags),
                ("libcopy",  "Copy library types",       _step_libcopy),
                ("prodiag",  "Create 3 - Alarms folder", _step_prodiag),
                ("blocks",   "Import blocks",            _step_import_blocks),
                ("move",     "Reorganise block folders", _step_move_blocks),
                ("compile",  "Compile PLC software",     _step_compile),
            ]

            for key, label, fn in tia_steps:
                yield _event({"type": "step_start", "key": key, "label": label})
                t0 = time.monotonic()
                try:
                    async for log_msg in fn(project_name, cfg_s, portal, plc, project):
                        yield _event({"type": "log", **log_msg})
                    yield _event({"type": "step_done", "key": key,
                                  "elapsed": f"{time.monotonic()-t0:.1f}s"})
                except Exception as exc:
                    yield _event({"type": "log", "level": "ERROR", "text": str(exc)})
                    yield _event({"type": "step_error", "key": key,
                                  "elapsed": f"{time.monotonic()-t0:.1f}s"})
                    yield _event({"type": "done", "results": _results_summary(error=str(exc))})
                    return

            yield _event({"type": "done", "results": _results_summary()})

        except Exception as exc:
            yield _event({"type": "error", "message": str(exc)})

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ── Project creation ───────────────────────────────────────────────────────────

def _create_project(project_name: str, tia_dir: str):
    """Launch TIA Portal, create new project, import AML hardware. Returns (portal, plc, project, logs)."""
    import siemens_tia_scripting as ts

    logs = []

    logs.append({"level": "INFO", "text": "Launching TIA Portal V20…"})
    portal = ts.open_portal(portal_mode=ts.Enums.PortalMode.WithGraphicalUserInterface)
    logs.append({"level": "INFO", "text": "TIA Portal open"})

    logs.append({"level": "INFO", "text": f"Creating project '{project_name}' in {tia_dir}…"})
    project = portal.create_project(
        target_directory_path=tia_dir,
        project_name=project_name,
        delete_existing_project=True,
    )
    logs.append({"level": "INFO", "text": "Project created"})

    # Delete stale import.log before AML import (TIA requirement)
    cfg.AML_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if cfg.AML_LOG_PATH.exists():
        cfg.AML_LOG_PATH.unlink()

    aml_name = session.aml_path.name
    logs.append({"level": "INFO", "text": f"Importing hardware from {aml_name}…"})
    project.import_cax_data(
        import_file_path=str(session.aml_path),
        log_file_path=str(cfg.AML_LOG_PATH),
    )

    plcs = project.get_plcs()
    if not plcs:
        raise RuntimeError(
            "No CPU PLCs found after AML import. "
            "AML must include a CPU module (S7-1x00, ET 200SP CPU variant, etc.). "
            f"Station detected: '{session.plc_device}' — this appears to be a remote IO head (no CPU). "
            "Add a CPU to your hardware configuration and re-export the AML."
        )
    plc = plcs[0]
    logs.append({"level": "INFO", "text": f"Hardware imported — PLC: {plc.get_name()}"})

    project.save()
    logs.append({"level": "INFO", "text": "Project saved"})

    return portal, plc, project, logs


# ── Pipeline step implementations ─────────────────────────────────────────────

async def _run_generate(project_name: str, rows) -> list[dict]:
    """Wrap generate_sources synchronously in a thread. Always stages to cfg.GENERATED_DIR.

    Returns list of {level, text} log dicts.
    """
    def _sync():
        from pipeline.generate import generate_all
        from pipeline.generate_tag_tables import validate
        from pipeline.resolve import load_udts, load_fbs, build_sig_lookup, detect_device_udts

        udts = load_udts()
        ctrl_fbs, sim_fbs = load_fbs()

        device_udt_by_path = {
            d.path: d.udt
            for d in session.devices
            if d.udt and d.status == "Resolved"
        }
        top_udt_map: dict[tuple, str] = {}
        for r in rows:
            if not r.instance:
                continue
            top_dev = r.instance.split(".")[0]
            path = f"{r.area}.{top_dev}" if r.area else top_dev
            key = (r.cpu, r.area, top_dev)
            if key not in top_udt_map:
                if path in device_udt_by_path:
                    top_udt_map[key] = device_udt_by_path[path]

        if not top_udt_map:
            sig_lookup = build_sig_lookup(udts)
            top_udt_map = detect_device_udts(rows, udts, sig_lookup)

        out_dir = cfg.GENERATED_DIR / project_name

        tag_errors, tag_warnings, _ = validate(rows)
        msgs: list[dict] = []
        for w in tag_warnings:
            msgs.append({"level": "WARN", "text": f"Tag table: {w}"})
        for e in tag_errors:
            msgs.append({"level": "ERROR", "text": f"Tag table: {e}"})

        files = generate_all(
            rows=rows, top_udt_map=top_udt_map, udts=udts,
            ctrl_fbs=ctrl_fbs, sim_fbs=sim_fbs, out_dir=out_dir,
        )
        for f in files:
            msgs.append({"level": "INFO", "text": f"Wrote {f}"})

        tag_files = [f for f in files if "PLC tags" in f]
        if not tag_files:
            msgs.append({
                "level": "WARN",
                "text": "No tag tables written — all IO rows have empty or invalid addresses. "
                        "Fill in the Address column (%I0.0, %Q0.0, …) in the IO list.",
            })

        return msgs

    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _sync)


# ── Library copy helpers ───────────────────────────────────────────────────────

def _latest_version_str(versions) -> str:
    from packaging.version import Version
    parsed = []
    for v in versions:
        try:
            parsed.append((Version(v), v))
        except Exception:
            parsed.append((Version("0.0.0"), v))
    return max(parsed, key=lambda x: x[0])[1] if parsed else "0.0.0"


def _build_needed_type_map() -> dict[str, str]:
    """Return {type_name: ""} for all library types needed by session devices.

    Includes:
    - UDT types (e.g. UDT_Filter_2_sleeves) and their sub-device UDTs
    - Controlling FB types (e.g. Filter_2_sleeves)
    - Simulation FB types (e.g. SS_valve_simulator)

    Folder is always "" — types placed at project library root.
    Description field is not used: it now contains human-readable comments,
    not folder paths, so using it would create garbage folder names in TIA.
    """
    import json
    manifest = json.loads(cfg.MANIFEST_PATH.read_text())
    needed_udts = {d.udt for d in session.devices if d.udt and d.status == "Resolved"}

    # Expand to include sub-device UDTs (one level deep covers all current library types)
    expanded = set(needed_udts)
    for udt_name in needed_udts:
        for field_info in manifest.get("udts", {}).get(udt_name, {}).get("devices", {}).values():
            sub_udt = field_info.get("type", "") if isinstance(field_info, dict) else ""
            if sub_udt and sub_udt.startswith("UDT_") and sub_udt not in expanded:
                expanded.add(sub_udt)

    type_to_folder: dict[str, str] = {}
    for udt_name in expanded:
        type_to_folder[udt_name] = ""
        fb_entry = manifest.get("fbs", {}).get(udt_name)
        if not fb_entry:
            continue
        ctrl = fb_entry.get("ctrl")
        sim  = fb_entry.get("sim")
        if ctrl:
            type_to_folder[ctrl["name"]] = ""
        if sim:
            type_to_folder[sim["name"]] = ""
    return type_to_folder


async def _step_libcopy(project_name: str, cfg_s, portal, plc, project):
    """Copy needed FB types from global library → project library, then instantiate."""
    lib_path = cfg.LIBRARY_PATH

    def _sync():
        logs = []

        # Determine which library types are needed and their correct PLC folders (from manifest)
        type_to_folder = _build_needed_type_map()
        udt_types = sorted(n for n in type_to_folder if n.startswith("UDT_"))
        fb_types  = sorted(n for n in type_to_folder if not n.startswith("UDT_"))
        logs.append({"level": "INFO",
                     "text": f"Need {len(udt_types)} UDT type(s): {', '.join(udt_types)}"})
        logs.append({"level": "INFO",
                     "text": f"Need {len(fb_types)} FB type(s): {', '.join(fb_types)}"})

        # ── Phase 1: pythonnet — copy needed types from global lib to project library ─
        try:
            import pythonnet
            pythonnet.load("netfx")
        except AttributeError:
            pass
        import clr
        sys.path.insert(0, str(cfg.TIA_PUBLIC_API))
        if cfg.TIA_BIN_API.exists():
            sys.path.insert(0, str(cfg.TIA_BIN_API))
        clr.AddReference("Siemens.Engineering")
        import System
        import Siemens.Engineering as SE
        from Siemens.Engineering import TiaPortal

        portal_pn, project_pn = None, None
        for proc in TiaPortal.GetProcesses():
            try:
                p = proc.Attach()
            except Exception:
                continue
            projs = list(p.Projects)
            if projs:
                portal_pn, project_pn = p, projs[0]
                break

        if project_pn is None:
            raise RuntimeError("No open TIA Portal project found via pythonnet")

        gl = portal_pn.GlobalLibraries.Open(
            System.IO.FileInfo(str(lib_path)), SE.OpenMode.ReadOnly
        )

        entries = []  # {name, plc_folder, latest_version, copy_ok}
        copied = 0
        remaining = set(type_to_folder.keys())

        def walk(folder, path):
            nonlocal copied
            if not remaining:
                return  # all needed types found — stop early
            folder_path = f"{path}/{folder.Name}" if path else folder.Name
            for t in folder.Types:
                if t.Name not in remaining:
                    continue
                remaining.discard(t.Name)
                versions = [str(v.VersionNumber) for v in t.Versions]
                latest = _latest_version_str(versions)
                entry = {
                    "name": t.Name,
                    "plc_folder": folder_path.removeprefix("Types/") if folder_path != "Types" else "",
                    "latest_version": latest,
                    "copy_ok": False,
                }
                try:
                    type_obj = list(t.Versions)[0].TypeObject
                    type_obj.UpdateLibrary(project_pn.ProjectLibrary)
                    entry["copy_ok"] = True
                    copied += 1
                    logs.append({"level": "INFO", "text": f"Copied {t.Name} → project library"})
                except Exception as e:
                    logs.append({"level": "WARN",
                                 "text": f"Copy failed {t.Name}: {str(e).split(chr(10))[0]}"})
                entries.append(entry)
            for sub in folder.Folders:
                walk(sub, folder_path)

        walk(gl.TypeFolder, "")
        gl.Close()

        if remaining:
            for name in remaining:
                logs.append({"level": "ERROR",
                             "text": f"Type '{name}' not found in library — check library path and type name"})
            logs.append({"level": "ERROR",
                         "text": f"{len(remaining)} required type(s) missing from library — "
                                  "blocks using these types will fail to compile"})
        logs.append({"level": "INFO",
                     "text": f"Phase 1 done: {copied}/{len(type_to_folder)} types copied"})

        # ── Phase 2: siemens_tia_scripting — instantiate from project library ─────
        # FBs first: TIA auto-instantiates UDT dependencies at the correct path.
        # Then standalone UDTs (no corresponding FB). Instantiating UDTs before FBs
        # causes "instance exists in another path" conflicts.
        proj_lib = project.get_project_library()
        ok = fail = skip = 0
        fbs_first = sorted(entries, key=lambda e: (0 if not e["name"].startswith("UDT_") else 1, e["name"]))
        for e in fbs_first:
            if not e["copy_ok"]:
                skip += 1
                continue
            try:
                lt = proj_lib.find_library_type(library_type_name=e["name"])
                versions = lt.get_versions()
                version_map = {str(v.get_version_number()): v for v in versions}
                ver_obj = version_map.get(e["latest_version"]) or (list(versions)[0] if versions else None)
                if ver_obj is None:
                    fail += 1
                    continue
                inst_kw: dict = {"device_name": plc.get_name()}
                if e["plc_folder"]:
                    inst_kw["folder_path"] = e["plc_folder"]
                ver_obj.instantiate(**inst_kw)
                ok += 1
                loc = f" → {e['plc_folder']}" if e["plc_folder"] else ""
                logs.append({"level": "INFO", "text": f"Instantiated {e['name']}{loc}"})
            except Exception as ex:
                full = str(ex)
                short = full.split("\n")[0]
                already = (
                    "instance exists" in full.lower()
                    or "cannot instantiate" in short.lower()
                    or "createfrom" in short.lower()
                )
                if already:
                    skip += 1
                    logs.append({"level": "INFO", "text": f"Skip {e['name']}: already instantiated"})
                else:
                    fail += 1
                    logs.append({"level": "ERROR",
                                 "text": f"Instantiate failed {e['name']}: {short}"})

        level = "ERROR" if fail > 0 else "INFO"
        logs.append({"level": level,
                     "text": f"Phase 2 done: {ok} instantiated, {fail} failed, {skip} skipped"})
        return logs

    loop = asyncio.get_event_loop()
    log_list = await loop.run_in_executor(_TIA_EXEC, _sync)
    for msg in log_list:
        yield msg



async def _step_import_blocks(project_name: str, cfg_s, portal, plc, project):
    """Import generated program blocks (SimaticSD .s7dcl) in a single pass.

    TIA recreates the source directory hierarchy as block groups on import —
    1 - Mapping/, 2 - Simulation/, and nested Instances/ subfolders are all
    preserved.  SimaticSD format handles internal import ordering (DBs before
    functions) automatically within the single import call.
    """
    import shutil
    import tempfile as _tf
    blocks_dir = cfg.GENERATED_DIR / project_name / "PLC_1" / "Program blocks"
    loop = asyncio.get_event_loop()

    def _mirror_and_import() -> int:
        """Mirror full blocks_dir hierarchy (.s7dcl only) to a temp dir then import."""
        with _tf.TemporaryDirectory(prefix="nte_blk_") as tmp:
            tmp_path = Path(tmp)
            count = 0
            for f in blocks_dir.rglob("*"):
                if not f.is_file() or f.suffix != ".s7dcl":
                    continue
                dst = tmp_path / f.relative_to(blocks_dir)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dst)
                count += 1
            if count:
                plc.import_blocks(import_root_directory=str(tmp_path))
            return count

    count = await loop.run_in_executor(_TIA_EXEC, _mirror_and_import)
    yield {"level": "INFO", "text": f"Pass 1: {count} block(s) imported"}


async def _step_import_tags(project_name: str, cfg_s, portal, plc, project):
    tags_dir = str(cfg.GENERATED_DIR / project_name / "PLC_1" / "PLC tags")
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(_TIA_EXEC, lambda: plc.import_plc_tags(import_root_directory=tags_dir))
    yield {"level": "INFO", "text": f"Tag tables imported from {tags_dir}"}


async def _step_prodiag(project_name: str, cfg_s, portal, plc, project):
    """Create '3 - Alarms' block group via import_blocks folder-hierarchy recreation.

    TIA Openness V20 has no ProDiag FB creation API — the block must be added
    manually after the pipeline completes:
      Program blocks → 3 - Alarms → Add new block → FB → Language: ProDiag
    TIA will auto-generate the instance DB and alarm OBs.
    """
    import tempfile as _tf

    def _sync():
        logs = []
        _PLACEHOLDER = "_NTE_Prodiag_Init"
        placeholder_s7dcl = (
            '{\n'
            '    S7_EditorMode := "SCL";\n'
            '    S7_GenerateENOforSCL := "TRUE";\n'
            '    S7_IECCheck := "TRUE";\n'
            '    S7_Optimized := "TRUE";\n'
            '    S7_Version := "0.1"\n'
            '}\n'
            'FUNCTION "_NTE_Prodiag_Init" : Void\n'
            '    { S7_Language := "SCL" }\n'
            '    NETWORK\n'
            '    END_NETWORK\n'
            'END_FUNCTION\n'
        )
        # Import a placeholder block inside a "3 - Alarms/" subdir so TIA creates
        # the folder group automatically (import_blocks recreates directory hierarchy).
        with _tf.TemporaryDirectory(prefix="nte_prodiag_") as tmp:
            tmp_path = Path(tmp)
            alarm_dir = tmp_path / "3 - Alarms"
            alarm_dir.mkdir()
            (alarm_dir / f"{_PLACEHOLDER}.s7dcl").write_text(placeholder_s7dcl, encoding="utf-8")
            try:
                plc.import_blocks(import_root_directory=str(tmp_path))
                logs.append({"level": "INFO", "text": "Created block group '3 - Alarms'"})
            except Exception as ex:
                short = str(ex).split("\n")[0]
                logs.append({"level": "WARN",
                             "text": f"'3 - Alarms' folder creation: {short}"})

        # Delete the placeholder block (ignore if already gone or not found)
        try:
            for block in plc.get_program_blocks(folder_path="3 - Alarms"):
                if block.get_name() == _PLACEHOLDER:
                    block.delete()
                    break
        except Exception:
            pass

        logs.append({
            "level": "WARN",
            "text": (
                "ProDiag FB must be created manually: "
                "Program blocks → 3 - Alarms → Add new block → FB → Language: ProDiag. "
                "TIA will auto-generate the instance DB and alarm OBs."
            ),
        })
        return logs

    loop = asyncio.get_event_loop()
    log_list = await loop.run_in_executor(_TIA_EXEC, _sync)
    for msg in log_list:
        yield msg


async def _step_move_blocks(project_name: str, cfg_s, portal, plc, project):
    """Verify instance DBs landed in the correct area subfolders after import.

    import_blocks() recreates the source directory hierarchy inside the PLC group
    structure (doc §2.2.23: target_folder_path is the base where the imported
    hierarchy is recreated).  This step confirms placement and warns on any
    anomalies without attempting a move — siemens_tia_scripting has no move API.
    """
    blocks_dir = cfg.GENERATED_DIR / project_name / "PLC_1" / "Program blocks"

    def _sync():
        logs = []
        # Collect {block_stem → expected TIA folder path} for all sub-folder .s7dcl files.
        # Root-level blocks (Plant, HMI, Main) are excluded — they stay at the root.
        expected: dict[str, str] = {}
        for f in blocks_dir.rglob("*.s7dcl"):
            rel = f.relative_to(blocks_dir)
            if len(rel.parts) <= 1:
                continue
            expected[f.stem] = "/".join(rel.parts[:-1])

        if not expected:
            logs.append({"level": "INFO", "text": "No instance DBs to verify"})
            return logs

        # Dump actual location of every expected block for diagnostics
        all_blocks = plc.get_program_blocks()
        actual: dict[str, str] = {}
        for b in all_blocks:
            try:
                actual[b.get_name()] = b.get_path()
            except Exception:
                pass

        ok = missing = 0
        for block_name, folder_path in sorted(expected.items()):
            actual_path = actual.get(block_name)
            if actual_path is not None:
                # Normalise separators for comparison
                if actual_path.replace("\\", "/").rstrip("/") == folder_path.rstrip("/"):
                    ok += 1
                else:
                    missing += 1
                    logs.append({
                        "level": "WARN",
                        "text": f"'{block_name}': expected '{folder_path}', actual '{actual_path}'",
                    })
            else:
                missing += 1
                logs.append({
                    "level": "WARN",
                    "text": f"'{block_name}' not found anywhere in project",
                })

        level = "WARN" if missing else "INFO"
        logs.append({
            "level": level,
            "text": f"Block placement: {ok} in correct folder, {missing} misplaced/missing",
        })
        return logs

    loop = asyncio.get_event_loop()
    log_list = await loop.run_in_executor(_TIA_EXEC, _sync)
    for msg in log_list:
        yield msg


async def _step_compile(project_name: str, cfg_s, portal, plc, project):
    yield {"level": "INFO", "text": "Compiling PLC software…"}
    loop = asyncio.get_event_loop()
    has_errors = await loop.run_in_executor(_TIA_EXEC, plc.compile_software)
    if has_errors:
        raise RuntimeError("Compilation failed — check TIA Portal for error details")
    yield {"level": "INFO", "text": "Compilation successful"}


def _results_summary(error: str | None = None) -> dict:
    return {
        "signals": len(session.parsed_rows),
        "devices": len(session.devices),
        "error": error,
    }
