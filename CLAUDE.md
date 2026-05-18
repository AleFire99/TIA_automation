# tia-automation — CLAUDE.md

## Purpose

Automation tool for generating the initial PLC project structure from an Excel/CSV IO list.
Reads `dist/library_manifest.json` (produced by tia-knowledge) as source of truth for
UDT structure and FB names, then generates ready-to-import TIA Portal source files.

Provides a web UI (FastAPI + React) for engineers to upload an IO list, review resolved
devices, and trigger the full pipeline with live progress streaming.

---

## Repository Layout

```
tia-automation/
├── pipeline/                    ← pure business logic (no UI dependency)
│   ├── parse.py                 ← Excel/CSV → list[Row]
│   ├── resolve.py               ← Instance path → UDT/FB via manifest
│   ├── generate.py              ← Jinja2 → .s7dcl source files
│   ├── generate_tag_tables.py   ← Jinja2 → TIA Document XML tag tables
│   └── tia_import.py            ← siemens_tia_scripting orchestration
├── templates/                   ← Jinja2 .j2 templates
├── app/                         ← FastAPI web server (the UI)
│   ├── main.py                  ← FastAPI app + router mounting
│   ├── state.py                 ← PipelineConfig, session state
│   ├── aml_parser.py            ← AML hardware config parser
│   └── routes/
│       ├── config.py            ← GET/POST /api/config
│       ├── devices.py           ← GET/PATCH /api/devices
│       ├── dialog.py            ← Windows tkinter file/folder pickers
│       ├── files.py             ← POST /api/files (upload IO list + AML)
│       ├── manifest.py          ← GET /api/manifest
│       └── pipeline.py          ← POST /api/pipeline (SSE streaming)
├── frontend/                    ← Vite + React 19 source
│   └── src/
├── tests/
│   ├── fixtures/                ← CSV test IO lists
│   └── test_*.py
├── io_lists/                    ← template + sample IO lists
├── generated/                   ← gitignored pipeline output
├── dist/
│   └── library_manifest.json    ← local fallback copy (primary: tia-knowledge/dist/)
├── config.py                    ← path constants (reads config.toml)
└── config.toml                  ← TIA paths + knowledge repo location
```

---

## Python Environment

- Python **3.12.x strictly** — siemens_tia_scripting is cp312 only
- Package manager: `uv`
- Wheel: `C:\Users\user015\Documents\109742322_TIA_Scripting_Python_CODE_V1_2_1\install\siemens_tia_scripting-1.2.1-cp312-cp312-win_amd64.whl`
- Import pattern: `import siemens_tia_scripting as ts`

---

## Manifest Source of Truth

`config.toml [knowledge].manifest_path` → points to `../tia-knowledge/dist/library_manifest.json`.
`config.py` resolves this path and falls back to `dist/library_manifest.json` if the
tia-knowledge repo isn't co-located.

**Never edit `dist/library_manifest.json` manually** — it's produced by tia-knowledge.
To update: run `python scripts/generate_docs.py` in tia-knowledge.

---

## Pipeline Flow

```
Excel/CSV IO list  (parse.py)
    → list[Row]   (resolve.py: reads manifest, signature-matches UDTs)
    → device_udt_map   (generate.py: renders Jinja2 → .s7dcl files)
    → generated/<project>/PLC_1/
        ├── Program blocks/      .s7dcl files (Plant, HMI, FCs, instance DBs)
        └── PLC tags/            XML tag tables (Document format, TIA V20)
    → tia_import.py: create project → import hardware → instantiate library
                   → import sources → compile
```

---

## Running the Web UI

```bash
# Start backend (from repo root)
uv run python -m app.main     # opens browser at localhost:8765

# Or start frontend dev server (separate terminal)
cd frontend && npm run dev    # localhost:5173, proxies API to :8765
```

---

## Running the Pipeline (CLI)

```bash
# Parse + resolve + generate
uv run python pipeline/generate.py --project my_project --eio io_lists/my_project.xlsx

# Generate tag tables
uv run python pipeline/generate_tag_tables.py --project my_project

# TIA import (full run)
uv run python pipeline/tia_import.py --project my_project \
    --hardware io_lists/my_project.aml \
    --create-project --try-instantiate --import-sources --compile
```

---

## IO List Schema — Required Columns

| Column | Description |
|--------|-------------|
| `CPU` | PLC name (e.g., `ET 200SP`) |
| `IO_Type` | `DI`, `DO`, `AI`, `AO` |
| `Data_Type` | `BOOL`, `INT`, `DINT`, `REAL`, `WORD` |
| `Address` | ISA address (`%I0.0`, `%Q0.0`, etc.) |
| `Instance` | Device path (`XV01`, `TR01.XV01`) or `XV01:UDT_SS_Valve` override |
| `Tag_Table` | Tag table name (e.g., `DigitalInputs`) |
| `Tag_Name` | Signal name (ISA-5.1: `TR01.XV01.ZSL`) |
| `Description` | Human-readable description |

---

## Generated Block Structure (SimaticSD format)

```
Program blocks/
├── Main                OB1
├── Plant               GlobalDB — area structs typed by UDT
├── HMI                 GlobalDB — ack + manual_mode per device
├── 1 - Mapping/
│   ├── FC_IO_Map       Tags ↔ Plant signals
│   ├── FC_FB_Calls     FB instance calls (VAR_IN_OUT)
│   ├── FC_HMI_Wiring   HMI → Plant CMD
│   └── Instances/<Area>/
│       └── DB_<Area>.<Device>.s7dcl
└── 2 - Simulation/
    ├── FC_Simulation   Sim FB calls
    └── Instances/<Area>/
        └── DB_<Area>.<Device>_SIM.s7dcl
```

---

## Architecture Rules — NEVER override without discussion

- **External sources only** — `.s7dcl`, `.udt`, `.db` — never SimaticML XML for blocks
- **No Ladder** — everything SCL
- **No f-strings** for SCL/XML generation — always Jinja2 templates
- `import_blocks()` and `import_data_types()` take a **directory path**, not a file
- `compile_software()` returns `True` if there ARE errors — check `result == False`
- UDTs must be imported **before** blocks — always call `import_data_types()` first
- **Never call `siemens_tia_scripting` in unit tests** — mock it
- Use `project.start_transaction()` / `end_transaction()` for multi-step imports

---

## UDT Auto-detection

`resolve.py` matches devices by frozenset signature (device field names in manifest UDT).
Example: `{ZSL, ZSH, XY}` → `UDT_SS_Valve`.

Override syntax in IO list `Instance` column: `XV01:UDT_SS_Valve`.

---

## AleFire-Library Device Types

| UDT | Controlling FB | VAR_IN_OUT param | Sim FB |
|-----|----------------|------------------|--------|
| UDT_SS_Valve | SS_Butterfly_valve | XV | SS_valve_simulator |
| UDT_DS_Valve | DS_Butterfly_valve | XV | DS_valve_simulator |
| UDT_Pinch_Valve | Pinch_valve | XV | Pinch_valve_simulator |
| UDT_Solenoid_valve | Solenoid_valve | XY | — |
| UDT_Gate_Door | Gate_door | gate_door | Gate_door_sim |
| UDT_Pinch_diverter | Pinch_diverter | DIV | Pinch_diverter_simulator |
| UDT_PTD_IO | Plug_Type_Diverter | ptd_Diverter | — |
| UDT_Filter_1_sleeve | Filter_1_sleeve | filter | — |
| UDT_Filter_2_sleeves | Filter_2_sleeves | filter | — |
| UDT_Load_cells | Load_cells | batch | — |
| UDT_Nolvac | Nolvac | VC | — |

Source of truth: `dist/library_manifest.json` (from tia-knowledge).

---

## Known Gotchas — TIA Portal V20 / siemens_tia_scripting v1.2.1

1. `version.instantiate()` NullReferenceException from GlobalLibrary — use project library
   copy via pythonnet (see `tests/test_bulk_lib_instantiate.py` Approach C)
2. `find_library_type()` returns null COM proxy, not Python `None` — catch exception
3. `import_plc_tags()` does not raise on failure — always check TIA logs
4. External source conflict on re-import — delete stale sources before each import
5. `import.log` must not exist before `import_cax_data()` — deleted automatically by pipeline
6. `write.lock` — ensure TIA Portal has project closed before `--create-project`
7. `version.instantiate()` fails if instance already exists — check before calling
8. UDTs must be imported before blocks — always `import_data_types()` first

---

## Testing Strategy

- All pipeline modules (parse, resolve, generate, generate_tag_tables) are unit-testable offline
- **Never** call `siemens_tia_scripting` in unit tests — mock it
- Fixtures: `tests/fixtures/*.csv`
- Run: `uv run pytest tests/ -x`

---

## Git Flow

| Branch | Purpose |
|--------|---------|
| `main` | Released state |
| `develop` | Integration |
| `feature/<name>` | Branched from `develop` |

Never commit directly to `main`.
