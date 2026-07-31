"""
Bulk test: copy ALL types from AleFire-Library global library to project library,
then instantiate every FB/FC (latest version) preserving the library folder structure.

Folder mapping:
  Library path  : Types/99 - Library/Objects/Valves/Butterfly/SS
  PLC folder    : Objects/Valves/Butterfly/SS

UDTs, HMI pop-ups/buttons/graphics are skipped for instantiation (not PLC blocks).
All types are still copied to the project library.

Run:
    uv run python tests/test_bulk_lib_instantiate.py
    uv run python tests/test_bulk_lib_instantiate.py --dry-run   (copy only, no instantiate)
"""

import sys
import argparse
import re
from pathlib import Path
from packaging.version import Version

LIBRARY_PATH   = Path(r"C:\Users\user015\Desktop\Projects\Libreria software\AleFire-Library\AleFire-Library.al21")
TIA_PUBLIC_API = Path(r"C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48")
TIA_BIN_API    = Path(r"C:\Program Files\Siemens\Automation\Portal V21\Bin\PublicAPI")

# Folder path prefix to strip when mapping to PLC folder
STRIP_PREFIX = "Types/99 - Library/"
# Folder to skip entirely (HMI graphics — no PLC equivalent)
SKIP_FOLDER_PATTERNS = [re.compile(r"^Types/Graphics")]
# Type name patterns to skip instantiation (UDTs + HMI screens)
SKIP_INSTANTIATE_PATTERNS = [
    re.compile(r"^UDT_"),
    re.compile(r"_popup$"),
    re.compile(r"_button$"),
    re.compile(r"_settings_popup$"),
    re.compile(r"^Checked\s"),
    re.compile(r"^Unchecked\s"),
    re.compile(r"^Butterfly valve$"),
    re.compile(r"^Valve$"),
    re.compile(r"^Valve_"),
    re.compile(r"_ON$"),
]


def _should_instantiate(type_name: str) -> bool:
    return not any(p.search(type_name) for p in SKIP_INSTANTIATE_PATTERNS)


def _latest_version(versions) -> str:
    """Return the highest semantic version string from an iterable of version strings."""
    parsed = []
    for v in versions:
        try:
            parsed.append((Version(v), v))
        except Exception:
            parsed.append((Version("0.0.0"), v))
    return max(parsed, key=lambda x: x[0])[1]


def _pn_bootstrap():
    try:
        import pythonnet
        pythonnet.load("netfx")
    except AttributeError:
        pass
    import clr
    sys.path.insert(0, str(TIA_PUBLIC_API))
    if TIA_BIN_API.exists():
        sys.path.insert(0, str(TIA_BIN_API))
    clr.AddReference("Siemens.Engineering.Base")
    import System
    return System


def _pn_get_project(System):
    from Siemens.Engineering import TiaPortal
    for proc in TiaPortal.GetProcesses():
        try:
            p = proc.Attach()
        except Exception:
            continue
        projs = list(p.Projects)
        if projs:
            return p, projs[0]
    return None, None


# ── Phase 1: copy all types from global lib → project lib (pythonnet) ─────────
def phase1_copy_all(System):
    """
    Walks the global library TypeFolder recursively.
    For every CodeBlockLibraryType, calls TypeObject.UpdateLibrary(proj_lib).
    Returns list of dicts: {name, folder_path, latest_version, instantiate}.
    """
    import Siemens.Engineering as SE

    portal_pn, project_pn = _pn_get_project(System)
    if project_pn is None:
        sys.exit("[ERROR] No open project found via pythonnet.")

    proj_lib = project_pn.ProjectLibrary
    gl = portal_pn.GlobalLibraries.Open(
        System.IO.FileInfo(str(LIBRARY_PATH)), SE.OpenMode.ReadOnly
    )

    entries = []   # {name, folder_path, latest_version, instantiate, copy_ok, copy_err}
    copied  = 0
    skipped = 0

    def walk(folder, path):
        nonlocal copied, skipped
        folder_path = f"{path}/{folder.Name}" if path else folder.Name

        # Skip entire folders (e.g. Graphics)
        if any(p.match(folder_path) for p in SKIP_FOLDER_PATTERNS):
            print(f"  [SKIP folder] {folder_path}")
            skipped += 1
            return

        for t in folder.Types:
            versions = [str(v.VersionNumber) for v in t.Versions]
            latest   = _latest_version(versions)

            # Build PLC folder by stripping library prefix
            plc_folder = folder_path
            if plc_folder.startswith(STRIP_PREFIX):
                plc_folder = plc_folder[len(STRIP_PREFIX):]

            entry = {
                "name":           t.Name,
                "folder_path":    folder_path,
                "plc_folder":     plc_folder,
                "latest_version": latest,
                "instantiate":    _should_instantiate(t.Name),
                "copy_ok":        False,
                "copy_err":       None,
            }

            try:
                # TypeObject is the same object regardless of version
                type_obj = list(t.Versions)[0].TypeObject
                type_obj.UpdateLibrary(proj_lib)
                entry["copy_ok"] = True
                copied += 1
                print(f"  [COPY OK] {t.Name} (latest: {latest}) -> {plc_folder}")
            except Exception as e:
                entry["copy_err"] = str(e).split("\n")[0]
                print(f"  [COPY XX] {t.Name}: {entry['copy_err']}")

            entries.append(entry)

        for sub in folder.Folders:
            walk(sub, folder_path)

    walk(gl.TypeFolder, "")
    gl.Close()
    print(f"\n  Copied: {copied}  Skipped/failed: {len(entries) - copied}")
    return entries


# ── Phase 2: instantiate from project lib (siemens_tia_scripting) ─────────────
def phase2_instantiate(entries, plc, proj_lib):
    """
    For each entry where instantiate=True and copy_ok=True,
    finds the latest version in the project library and calls instantiate().
    """
    results = {"ok": [], "fail": [], "skip": []}

    for e in entries:
        if not e["copy_ok"]:
            results["skip"].append((e["name"], "copy failed"))
            continue
        if not e["instantiate"]:
            results["skip"].append((e["name"], "UDT/HMI - skip"))
            continue

        # Find in project library
        try:
            lt = proj_lib.find_library_type(library_type_name=e["name"])
        except Exception as ex:
            results["fail"].append((e["name"], f"find_library_type error: {ex}"))
            continue
        if lt is None:
            results["fail"].append((e["name"], "not found in project library"))
            continue

        try:
            versions = lt.get_versions()
        except Exception as ex:
            results["fail"].append((e["name"], f"get_versions error: {ex}"))
            continue

        # Match latest version
        version_map = {str(v.get_version_number()): v for v in versions}
        ver_obj = version_map.get(e["latest_version"])
        if ver_obj is None:
            # Fall back to any version
            ver_obj = list(versions)[0] if versions else None
        if ver_obj is None:
            results["fail"].append((e["name"], "no versions available"))
            continue

        try:
            ver_obj.instantiate(
                device_name=plc.get_name(),
                folder_path=e["plc_folder"],
            )
            results["ok"].append((e["name"], e["plc_folder"], str(ver_obj.get_version_number())))
            print(f"  [INST OK] {e['name']} v{ver_obj.get_version_number()} -> {e['plc_folder']}")
        except Exception as ex:
            short = str(ex).split("\n")[0]
            results["fail"].append((e["name"], short))
            print(f"  [INST XX] {e['name']}: {short}")

    return results


# ── main ──────────────────────────────────────────────────────────────────────
def run(dry_run: bool):
    import siemens_tia_scripting as ts

    print("\n=== Phase 0: attach ===")
    portal = ts.attach_portal()
    proj   = portal.get_project()
    plcs   = proj.get_plcs()
    if not plcs:
        sys.exit("[ERROR] No PLCs found.")
    plc      = plcs[0]
    proj_lib = proj.get_project_library()
    print(f"  PLC: {plc.get_name()}")

    print("\n=== Phase 1: pythonnet copy all global lib types -> project library ===")
    System = _pn_bootstrap()
    entries = phase1_copy_all(System)

    if dry_run:
        print("\n--dry-run: skipping instantiation.")
        return

    print("\n=== Phase 2: instantiate from project library ===")
    inst_results = phase2_instantiate(entries, plc, proj_lib)

    # ── Summary ──────────────────────────────────────────────────────────────
    ok_list   = inst_results["ok"]
    fail_list = inst_results["fail"]
    skip_list = inst_results["skip"]

    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    print(f"  Total types in library : {len(entries)}")
    print(f"  Copied to project lib  : {sum(1 for e in entries if e['copy_ok'])}")
    print(f"  Instantiated [OK]      : {len(ok_list)}")
    print(f"  Instantiated [FAIL]    : {len(fail_list)}")
    print(f"  Skipped (UDT/HMI/err) : {len(skip_list)}")

    if ok_list:
        print("\n  [OK] instantiated:")
        for name, folder, ver in ok_list:
            print(f"    {name} v{ver}  ->  {folder}")

    if fail_list:
        print("\n  [FAIL] instantiation errors:")
        for name, reason in fail_list:
            print(f"    {name}: {reason[:80]}")

    print("=" * 70)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="Copy to project library only, skip instantiation")
    args = parser.parse_args()
    run(args.dry_run)
