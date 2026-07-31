"""
TIA Portal import pipeline for customer projects.

Phases (run in order, or selectively via flags):
  1. --create-project   Start TIA Portal, create fresh project, import AML hardware, open library
  2a.--try-instantiate  Instantiate AleFire-Library types via GlobalLibrary API (fresh proxy)
  2b.--import-library   Import AleFire-Library UDTs+FBs from library_sources/ (fallback)
  3. --import-sources   Import generated UDTs, program blocks, and PLC tags
  4. --compile          Compile PLC software

Typical full run (using library API):
    uv run python automation/io_pipeline/tia_import.py \\
        --project my_project \\
        --hardware io_lists/my_project.aml \\
        --create-project --try-instantiate --import-sources --compile

If --try-instantiate fails (instantiate() NullRef — known v1.2.1 bug), use --import-library:
    ... --create-project --import-library --import-sources --compile

Never call from unit tests — mock siemens_tia_scripting entirely.

Known gotchas:
  - import.log must not exist before import_cax_data() — deleted automatically
  - import_data_types() before import_blocks() — always
  - compile_software() returns True if there ARE errors (check result == False for success)
  - External source conflict on re-import: stale sources deleted before import
  - write.lock: close project in TIA Portal before --create-project
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

import config as cfg


# ---------------------------------------------------------------------------
# Library helper
# ---------------------------------------------------------------------------

def _ensure_library_open(portal, library_name: str, library_path: str):
    """Open GlobalLibrary for phase 1 (project creation only — not for type traversal).

    NOTE: get_global_library() returns a stale COM proxy across Python sessions.
    Never use this function's return value to call get_types() or find_library_type().
    Use _open_library_fresh() in try_instantiate() instead.
    """
    try:
        lib = portal.get_global_library(library_name=library_name)
        print(f"  Library already open: {library_name}")
        return lib
    except Exception:
        pass
    print(f"  Opening library: {library_path}")
    return portal.open_global_library(library_path=library_path)


# ---------------------------------------------------------------------------
# AML import log parser
# ---------------------------------------------------------------------------

def _parse_import_log(log_path: Path) -> None:
    if not log_path.exists():
        raise FileNotFoundError(f"AML import log not created: {log_path}")

    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    errors   = [l.strip() for l in lines if ": ERROR :" in l or ": ERROR:" in l]
    warnings = [l.strip() for l in lines if ": WARN :"  in l or ": WARN:"  in l]

    for w in warnings:
        print(f"  [WARN] {w}")

    if errors:
        raise RuntimeError(
            f"AML import reported {len(errors)} error(s):\n  " + "\n  ".join(errors)
        )


# ---------------------------------------------------------------------------
# External source cleanup
# ---------------------------------------------------------------------------

def _delete_external_sources(plc, names: set[str]) -> None:
    """Delete named external sources to avoid re-import conflict."""
    for src in plc.get_external_sources():
        if src.get_name() in names:
            print(f"  Deleting stale source: {src.get_name()}")
            src.delete()


def _source_names_in(directory: Path) -> set[str]:
    return (
        {p.stem for p in directory.rglob("*.scl")}
        | {p.stem for p in directory.rglob("*.db")}
        | {p.stem for p in directory.rglob("*.udt")}
        | {p.stem for p in directory.rglob("*.s7dcl")}
    )


# ---------------------------------------------------------------------------
# Phase 1 — Open TIA Portal, create project, import AML hardware, open library
# ---------------------------------------------------------------------------

def create_project(
    ts,
    aml_path: Path,
    project_name: str,
    lib_path: Path | None = None,
) -> object:
    """Start or attach to TIA Portal, create a fresh project, import AML hardware,
    and open the AleFire-Library.

    Tries ts.open_portal() first (starts a new TIA Portal instance); falls back to
    ts.attach_portal() (attaches to an already-running instance).

    Returns the project object.
    """
    print("Opening TIA Portal...")
    portal = None
    try:
        portal = ts.attach_portal()
        print(f"  Attached to running TIA Portal instance. PID: {portal.get_process_id()}")
    except Exception as attach_exc:
        print(f"  No running instance found ({attach_exc}); starting TIA Portal...")
        try:
            portal = ts.open_portal(
                portal_mode=ts.Enums.PortalMode.WithGraphicalUserInterface,
            )
            print(f"  Started new TIA Portal instance. PID: {portal.get_process_id()}")
        except Exception as open_exc:
            raise RuntimeError(
                f"Cannot open or attach to TIA Portal.\n"
                f"  attach_portal: {attach_exc}\n"
                f"  open_portal: {open_exc}"
            ) from open_exc

    print(f"Creating project '{project_name}'...")
    cfg.GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    project = portal.create_project(
        target_directory_path=str(cfg.GENERATED_DIR),
        project_name=project_name,
        delete_existing_project=True,
    )

    aml_path = aml_path.resolve()
    print(f"Importing hardware from {aml_path.name}...")
    if cfg.AML_LOG_PATH.exists():
        cfg.AML_LOG_PATH.unlink()

    ok = project.import_cax_data(
        import_file_path=str(aml_path),
        log_file_path=str(cfg.AML_LOG_PATH),
    )
    _parse_import_log(cfg.AML_LOG_PATH)

    if not ok:
        raise RuntimeError("import_cax_data returned False — check AML import log.")

    plcs = project.get_plcs()
    if not plcs:
        raise RuntimeError("No PLCs found after hardware import.")

    print(f"Hardware import OK — {len(plcs)} PLC(s):")
    for plc in plcs:
        print(f"  - {plc.get_name()}")

    resolved_lib = lib_path or cfg.LIBRARY_PATH
    if resolved_lib.exists():
        library_name = resolved_lib.stem
        print(f"Opening global library: {library_name}")
        try:
            _ensure_library_open(portal, library_name, str(resolved_lib))
            print(f"  Library open.")
        except Exception as e:
            print(f"  WARNING: Could not open library: {e}")
            print(f"  Open '{library_name}' manually in TIA Portal before running --instantiate-lib.")
    else:
        print(f"  WARNING: Library file not found at {resolved_lib}")
        print(f"  Set TIA_LIBRARY_PATH or pass --library to specify the correct path.")

    project.save()
    return project


# ---------------------------------------------------------------------------
# Phase 2a — Instantiate library types via GlobalLibrary → ProjectLibrary → PLC
# ---------------------------------------------------------------------------

def _open_library_fresh(portal, lib_path: Path):
    """Open GlobalLibrary via path for a fresh (non-stale) COM proxy.

    Always uses open_global_library(), never get_global_library().
    get_global_library() returns a stale proxy across Python sessions, causing
    NullReferenceException on get_types() / find_library_type().
    """
    return portal.open_global_library(library_path=str(lib_path))


def _build_lib_folder_map(lib, label: str = "library") -> dict[str, str]:
    """Traverse a library's type folder tree and return {type_name: folder_path}.

    folder_path uses forward-slash separators matching TIA Portal folder_path convention.
    Types at the root have an empty-string path.

    In siemens_tia_scripting v1.2.1, lib.get_types() returns a flat Python list of
    LibraryType objects (PDF documents it as returning LibraryTypeFolder, but the actual
    runtime return type is list). Folder info is extracted per-type via get_parent().
    """
    result: dict[str, str] = {}

    try:
        root = lib.get_types()
    except Exception as e:
        print(f"  [DBG] {label}.get_types() failed: {e}")
        return result

    print(f"  [DBG] {label}.get_types() -> {type(root).__name__}(len={len(root) if hasattr(root, '__len__') else '?'})")

    if isinstance(root, list):
        # Flat list of LibraryType objects.
        # get_path() / get_path_full() return the type's full path in the library;
        # strip the type name suffix to get the containing folder.
        for lt in root:
            try:
                name = lt.get_name()
            except Exception:
                continue
            folder = ""
            for method in ("get_path_full", "get_path"):
                try:
                    raw = str(getattr(lt, method)())
                    if raw:
                        parts = [p for p in raw.replace("\\", "/").split("/") if p]
                        # strip trailing component if it matches the type name
                        if parts and parts[-1] == name:
                            parts = parts[:-1]
                        folder = "/".join(parts)
                        break
                except Exception:
                    pass
            result[name] = folder

        # Debug: show first few paths and available methods if still all empty
        if not any(result.values()) and root:
            lt0 = root[0]
            interesting = [m for m in dir(lt0)
                           if not m.startswith("_") and
                           any(k in m.lower() for k in ("fold", "group", "parent", "path", "name"))]
            print(f"  [DBG] LibraryType attrs: {interesting}")
            for method in ("get_path_full", "get_path", "get_name"):
                try:
                    print(f"  [DBG] lt0.{method}() = {getattr(lt0, method)()!r}")
                except Exception as e:
                    print(f"  [DBG] lt0.{method}() -> {e}")
        return result

    # LibraryTypeFolder — traverse recursively
    def _walk(folder, parts: list[str]) -> None:
        try:
            for sub in folder.get_folders():
                try:
                    _walk(sub, parts + [sub.get_name()])
                except Exception:
                    pass
        except Exception as e:
            print(f"  [DBG] get_folders() at {'/'.join(parts) or 'root'}: {e}")
        try:
            for lt in folder.get_types():
                try:
                    result[lt.get_name()] = "/".join(parts)
                except Exception:
                    pass
        except Exception as e:
            print(f"  [DBG] get_types() at {'/'.join(parts) or 'root'}: {e}")

    _walk(root, [])
    return result


def try_instantiate(ts, project, lib_path: Path | None = None) -> None:
    """Instantiate AleFire-Library types into the PLC.

    Correct 3-layer TIA Portal library workflow:
      Global Library (read-only) -> Project Library (engineer drag-drops once) -> PLC instances

    Steps:
      1. open_global_library()         -- fresh COM proxy (avoids stale-proxy NullRef)
      2. project.get_project_library() -- get project library object
      3. Traverse project lib folder tree to map type_name -> folder_path
      4. For each type: find_library_type() -> get_versions() -> version.instantiate()
         with folder_path preserved from library structure

    PREREQUISITE: engineer must drag-drop all types from global library to project library
    in TIA Portal UI before running this phase.
    """
    import json

    portal = project.get_portal()
    resolved_lib = lib_path or cfg.LIBRARY_PATH

    if not resolved_lib.exists():
        print(f"  Library not found: {resolved_lib}")
        print("  Set TIA_LIBRARY_PATH in config.toml or pass --library.")
        return

    if not cfg.MANIFEST_PATH.exists():
        print(f"  Manifest not found: {cfg.MANIFEST_PATH}")
        return
    manifest = json.loads(cfg.MANIFEST_PATH.read_text(encoding="utf-8"))

    udt_names: list[str] = list(manifest.get("udts", {}).keys())
    fb_names: list[str] = []
    for entry in manifest.get("fbs", {}).values():
        for ctrl_entry in entry.get("ctrl") or []:
            fb_names.append(ctrl_entry["name"])
        if entry.get("sim"):
            fb_names.append(entry["sim"]["name"])
    fb_names = list(dict.fromkeys(fb_names))

    # FBs first — TIA Portal auto-instantiates UDT dependencies at the correct path.
    # Then standalone UDTs (internal types with no corresponding FB, e.g. UDT_DIGITAL_OUTPUT).
    # Instantiating UDTs before FBs causes "instance exists in another path" conflicts because
    # the UDT lands at root while the FB later expects it in a specific subfolder.
    fbs_with_udt = set(manifest.get("fbs", {}).keys())
    standalone_udts = [n for n in udt_names if n not in fbs_with_udt]
    all_names = fb_names + standalone_udts

    # Fresh GlobalLibrary proxy -- open_global_library(), never get_global_library()
    print(f"Opening library (fresh proxy): {resolved_lib.name}")
    try:
        global_lib = _open_library_fresh(portal, resolved_lib)
        print("  Library opened.")
    except Exception as e:
        print(f"  open_global_library failed: {e}")
        return

    print("Getting project library...")
    try:
        project_lib = project.get_project_library()
        print("  Project library obtained.")
    except Exception as e:
        print(f"  get_project_library() failed: {e}")
        print("  PREREQUISITE: In TIA Portal -> Libraries panel,")
        print(f"    drag all types from '{resolved_lib.stem}' (global) -> Project library")
        return

    # Build folder map: try global lib first (API works on fresh proxy),
    # fall back to project lib (API may differ).
    print("  Building folder map...")
    folder_map = _build_lib_folder_map(global_lib, label="global_lib")
    if not folder_map:
        print("  Global lib traversal empty, trying project lib...")
        folder_map = _build_lib_folder_map(project_lib, label="project_lib")

    if folder_map:
        print(f"  {len(folder_map)} types mapped:")
        for name, path in sorted(folder_map.items()):
            print(f"    {name}: {path or '(root)'}")
    else:
        print("  [WARN] Folder map empty -- types will be placed at root.")
        print(f"  PREREQUISITE: In TIA Portal -> Libraries panel,")
        print(f"    drag all types from '{resolved_lib.stem}' (global) -> Project library")

    for plc in project.get_plcs():
        plc_name = plc.get_name()
        print(f"\nInstantiating into PLC: {plc_name}")

        ok = err = not_found = 0
        for name in all_names:
            try:
                lib_type = project_lib.find_library_type(library_type_name=name)
            except Exception as e:
                print(f"  ! find_library_type({name!r}): {e}")
                err += 1
                continue
            if lib_type is None:
                not_found += 1
                continue
            try:
                versions = lib_type.get_versions()
            except Exception:
                # find_library_type returned null COM proxy -- type not in project library
                not_found += 1
                continue
            version = versions[-1] if versions else None
            if version is None:
                not_found += 1
                continue
            try:
                ver_str = version.get_version_number()
                folder = folder_map.get(name, "")
                inst_kwargs: dict = {"device_name": plc_name}
                if folder:
                    inst_kwargs["folder_path"] = folder
                version.instantiate(**inst_kwargs)
                loc = f" -> {folder}" if folder else ""
                print(f"  + {name} v{ver_str}{loc}")
                ok += 1
            except Exception as e:
                msg = str(e)
                if "an instance exists in the target device in another path" in msg:
                    # Type already pulled in as a dependency by an earlier FB — not an error
                    print(f"  ~ {name}: already present (dependency of earlier FB)")
                    ok += 1
                else:
                    print(f"  ! {name}: {e}")
                    err += 1

        print(f"\n  {ok} OK, {err} errors, {not_found} not in project library.")
        if not_found > 0:
            print("  -> Drag missing types from global library to project library in TIA Portal.")

    if ok > 0:
        project.save()
        print("  Project saved.")


# ---------------------------------------------------------------------------
# Phase 2 — Import AleFire-Library UDTs and FBs from library_sources/
# ---------------------------------------------------------------------------

def import_library_sources(ts, project) -> None:
    """Import AleFire-Library UDTs and FBs from library_sources/ into every PLC.

    Bypasses version.instantiate() (broken in v1.2.1 — NullReferenceException).
    UDTs must be imported before FBs; both use external source files.
    Stale sources are deleted before each import to avoid conflict on re-run.
    """
    if not cfg.UDT_SOURCES.exists() or not any(cfg.UDT_SOURCES.rglob("*.udt")):
        raise RuntimeError(
            f"No .udt files found in {cfg.UDT_SOURCES}\n"
            "Run wiki/scripts/export.py first to populate library_sources/."
        )
    if not cfg.FB_SOURCES.exists() or not any(cfg.FB_SOURCES.rglob("*.scl")):
        raise RuntimeError(
            f"No .scl files found in {cfg.FB_SOURCES}\n"
            "Run wiki/scripts/export.py first to populate library_sources/."
        )

    udt_names = {p.stem for p in cfg.UDT_SOURCES.rglob("*.udt")}
    fb_names  = {p.stem for p in cfg.FB_SOURCES.rglob("*.scl")}
    print(f"Library sources: {len(udt_names)} UDTs, {len(fb_names)} FBs")

    for plc in project.get_plcs():
        name = plc.get_name()
        print(f"Importing library into PLC: {name}")

        # Remove stale sources to avoid re-import conflict
        stale = udt_names | fb_names
        _delete_external_sources(plc, stale)

        txn = project.start_transaction(
            undo_text="Library Source Import",
            dialog_text="Importing AleFire-Library sources...",
        )
        try:
            print("  Importing UDTs...")
            plc.import_data_types(import_root_directory=str(cfg.UDT_SOURCES))
            print("  Importing FBs...")
            plc.import_blocks(import_root_directory=str(cfg.FB_SOURCES))
            project.end_transaction()
            print(f"  Library import OK.")
        except Exception as exc:
            project.end_transaction(rollback=True)
            raise RuntimeError(f"Library import failed (rolled back): {exc}") from exc

    project.save()


# ---------------------------------------------------------------------------
# Phase 3 — Import generated sources
# ---------------------------------------------------------------------------

def import_sources(ts, project, project_name: str, plc_name: str | None = None) -> None:
    """Import generated UDTs, program blocks, and PLC tags into the PLC."""
    gen_plc = cfg.GENERATED_DIR / project_name / "PLC_1"

    plcs = project.get_plcs()
    if not plcs:
        raise RuntimeError("No PLCs found in project.")

    if plc_name:
        target = next((p for p in plcs if p.get_name() == plc_name), None)
        if not target:
            raise ValueError(
                f"PLC '{plc_name}' not found. Available: {[p.get_name() for p in plcs]}"
            )
        plcs = [target]

    for plc in plcs:
        name = plc.get_name()
        print(f"Importing into PLC: {name}")

        # Clean stale external sources
        blocks_dir = gen_plc / "Program blocks"
        if blocks_dir.exists():
            stale = _source_names_in(blocks_dir)
            _delete_external_sources(plc, stale)

        project.start_transaction(
            undo_text="IO List Import",
            dialog_text="Importing generated sources...",
        )
        try:
            # UDTs first — blocks depend on them
            udt_dir = gen_plc / "PLC data types"
            if udt_dir.exists() and any(udt_dir.rglob("*.udt")):
                print("  Importing UDTs...")
                plc.import_data_types(import_root_directory=str(udt_dir))

            if blocks_dir.exists():
                # Delete default Ladder Main OB before importing the generated SCL one.
                for block in plc.get_program_blocks():
                    if block.get_name() == "Main":
                        block.delete()
                        print("  Deleted default Ladder Main OB.")
                        break
                print("  Importing program blocks...")
                plc.import_blocks(import_root_directory=str(blocks_dir))

            tags_dir = gen_plc / "PLC tags"
            if tags_dir.exists():
                # import_plc_tags takes CPU-named subfolder
                cpu_tags_dir = tags_dir / name
                if cpu_tags_dir.exists():
                    print("  Importing PLC tags...")
                    plc.import_plc_tags(import_root_directory=str(cpu_tags_dir))

            project.end_transaction()
            print(f"  Import OK.")

        except Exception as exc:
            project.end_transaction(rollback=True)
            raise RuntimeError(f"Import failed (rolled back): {exc}") from exc

    project.save()


# ---------------------------------------------------------------------------
# Phase 4 — Compile
# ---------------------------------------------------------------------------

def compile_plc(project, plc_name: str | None = None) -> None:
    """Compile PLC software. Raises on compile errors."""
    plcs = project.get_plcs()
    if not plcs:
        raise RuntimeError("No PLCs found in project.")

    if plc_name:
        plcs = [p for p in plcs if p.get_name() == plc_name]

    for plc in plcs:
        name = plc.get_name()
        plc.set_property("SupportSimulationDuringBlockCompilation", "True")
        print(f"Compiling: {name} ...")
        has_errors = plc.compile_software()
        if has_errors:
            raise RuntimeError(
                f"Compilation failed for '{name}' — check TIA Portal for error details."
            )
        print(f"  Compile OK.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="TIA Portal import pipeline for customer projects"
    )
    parser.add_argument("--project",  required=True, help="Project name (matches generated/<project>/)")
    parser.add_argument("--hardware", default=None,  help="Path to AML file (required for --create-project)")
    parser.add_argument("--library",  default=None,  help="Path to .al21 library file (default: cfg.LIBRARY_PATH)")
    parser.add_argument("--plc",      default=None,  help="Target PLC name (default: first PLC)")
    parser.add_argument("--tia-version", default=None, help="TIA Portal version string (e.g. 'V21')")

    parser.add_argument("--create-project",   action="store_true", help="Start TIA Portal, create project, import AML, open library")
    parser.add_argument("--try-instantiate",  action="store_true", help="Instantiate AleFire-Library types from GlobalLibrary API (fresh proxy via open_global_library)")
    parser.add_argument("--import-library",   action="store_true", help="Import AleFire-Library UDTs+FBs from library_sources/ (fallback)")
    parser.add_argument("--import-sources",   action="store_true", help="Import generated blocks/tags")
    parser.add_argument("--compile",          action="store_true", help="Compile PLC software")
    args = parser.parse_args()

    if not any([args.create_project, args.try_instantiate, args.import_library, args.import_sources, args.compile]):
        parser.error("Specify at least one phase: --create-project, --try-instantiate, --import-library, --import-sources, --compile")

    if args.create_project and not args.hardware:
        parser.error("--create-project requires --hardware <path/to.aml>")

    try:
        import siemens_tia_scripting as ts
    except ImportError:
        print(
            "ERROR: siemens_tia_scripting not installed.\n"
            "Run: uv pip install <path>\\siemens_tia_scripting-1.2.1-cp312-cp312-win_amd64.whl",
            file=sys.stderr,
        )
        sys.exit(1)

    lib_path = Path(args.library) if args.library else None

    project = None

    try:
        if args.create_project:
            aml_path = Path(args.hardware)
            if not aml_path.exists():
                sys.exit(f"AML file not found: {aml_path}")
            print("\n--- Phase 1: Create project + import hardware + open library ---")
            try:
                project = create_project(ts, aml_path, args.project, lib_path=lib_path)
            except Exception as exc:
                msg = str(exc)
                if "write.lock" in msg:
                    print("ERROR: TIA Portal has a project open with a file lock.")
                    print("  -> Close the project in TIA Portal, then re-run.")
                else:
                    print(f"ERROR: {exc}")
                sys.exit(1)
        else:
            # Attach to existing project
            project_file = cfg.GENERATED_DIR / args.project / f"{args.project}.ap20"
            if not project_file.exists():
                sys.exit(f"Project file not found: {project_file}\nRun --create-project first.")
            kwargs: dict = {
                "project_file_path": str(project_file),
                "portal_mode": ts.Enums.PortalMode.WithGraphicalUserInterface,
            }
            if args.tia_version:
                kwargs["version"] = args.tia_version
            project = ts.open_attach_project(**kwargs)

        if args.try_instantiate:
            print("\n--- Phase 2a: Instantiate library types (GlobalLibrary API) ---")
            try:
                try_instantiate(ts, project, lib_path=lib_path)
            except Exception as exc:
                print(f"ERROR: {exc}")
                sys.exit(1)

        if args.import_library:
            print("\n--- Phase 2b: Import AleFire-Library sources (fallback) ---")
            try:
                import_library_sources(ts, project)
            except Exception as exc:
                print(f"ERROR: {exc}")
                sys.exit(1)

        if args.import_sources:
            print("\n--- Phase 3: Import generated sources ---")
            try:
                import_sources(ts, project, args.project, plc_name=args.plc)
            except Exception as exc:
                print(f"ERROR: {exc}")
                sys.exit(1)

        if args.compile:
            print("\n--- Phase 4: Compile ---")
            try:
                compile_plc(project, plc_name=args.plc)
            except Exception as exc:
                print(f"ERROR: {exc}")
                sys.exit(1)

        print("\nDone.")

    except SystemExit:
        raise
    except Exception as exc:
        print(f"Unexpected error: {exc}", file=sys.stderr)
        if project:
            try:
                project.save()
            except Exception:
                pass
        sys.exit(1)


if __name__ == "__main__":
    main()
