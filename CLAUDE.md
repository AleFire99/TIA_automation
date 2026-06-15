# tia-automation — CLAUDE.md

## Purpose

Engineering automation suite for NTE pneumatic conveying projects. Primary input is
**plant.json** — a structured export from Autodesk Plant 3D (P&ID tool) via SQL.
Reads `library_manifest.json` (produced by tia-knowledge, exposed via Docker HTTP API)
as source of truth for UDT/FB structure.

**Tools provided:**
- **IO list generation** — plant.json → Excel IO list for engineer review
- **AML sanity check** — cross-validate plant.json IO counts against hardware config
- **PLC code generation** — plant.json + manifest → TIA Portal .s7dcl source files
- **Document generation** — acceptance certificates (Excel), software specs, network diagrams
- **Web UI orchestrator** — FastAPI + React, coordinates all tools with live SSE feedback

> Legacy xlsx/csv IO list upload still supported for backward compatibility.

---

## Repository Layout

```
tia-automation/
├── schemas/
│   └── plant.json               ← JSON Schema (draft-2020-12) for plant.json v1.0.0
│
├── pipeline/                    ← pure business logic (no UI dependency)
│   ├── plant_model.py           ← PlantModel dataclasses, load/validate, bridge fns
│   ├── manifest_client.py       ← HTTP fetch (tia-knowledge Docker) + filesystem fallback
│   ├── parse.py                 ← Excel/CSV → list[Row]  (legacy + io_list validation)
│   ├── resolve.py               ← Instance path → UDT/FB via manifest
│   ├── generate.py              ← Jinja2 → .s7dcl source files
│   ├── generate_tag_tables.py   ← Jinja2 → TIA Document XML tag tables
│   ├── render_docs.py           ← YAML template → Markdown document renderer
│   └── tia_import.py            ← siemens_tia_scripting orchestration
│
├── tools/                       ← standalone CLI tools
│   ├── io_list_gen.py           ← plant.json → io_list.xlsx
│   ├── aml_check.py             ← plant.json + .aml → validation report
│   └── doc_gen/
│       ├── spec.py              ← software specification (Markdown)
│       ├── network.py           ← network architecture (Markdown)
│       └── acceptance_cert/     ← acceptance certificate (Excel, bilingual EN/IT)
│           ├── generate.py      ← openpyxl Excel generator (ported from standalone)
│           ├── bridge.py        ← plant.json → AC project YAML
│           └── components/specs/  ← 14 YAML component specs (bbu, filter, nol_vac, ...)
│
├── doc_templates/               ← YAML document structure templates
│   ├── spec.yaml                ← software specification template
│   └── network.yaml             ← network architecture template
│
├── templates/                   ← Jinja2 .j2 templates for code gen
│
├── app/                         ← FastAPI web server (orchestrator UI)
│   ├── main.py                  ← FastAPI app + router mounting
│   ├── state.py                 ← Session state (centers on PlantModel)
│   ├── aml_parser.py            ← AML hardware config parser
│   └── routes/
│       ├── plant.py             ← POST/GET /api/plant (upload plant.json)
│       ├── io_list.py           ← GET /api/io-list (generate + download xlsx)
│       ├── aml_check.py         ← POST /api/aml-check
│       ├── doc_gen.py           ← POST /api/docs/{type}
│       ├── config.py            ← GET/POST /api/config
│       ├── devices.py           ← GET/PATCH /api/devices
│       ├── dialog.py            ← Windows tkinter file/folder pickers
│       ├── files.py             ← upload IO list (.xlsx/.csv) + AML
│       ├── manifest.py          ← GET /api/manifest (via manifest_client)
│       └── pipeline.py          ← POST /api/pipeline (SSE streaming)
│
├── frontend/                    ← Vite + React 19 source
│   └── src/screens/
│       ├── Screen1Upload.jsx    ← upload plant.json + AML
│       ├── Screen2Review.jsx    ← review/edit devices
│       ├── Screen3IOList.jsx    ← preview + download IO list xlsx
│       ├── Screen4Config.jsx    ← project config
│       ├── Screen5DocGen.jsx    ← document generation + download
│       └── Screen6Run.jsx       ← TIA Portal import (SSE)
│
├── tests/
│   ├── fixtures/                ← CSV + plant.json test fixtures
│   └── test_*.py
│
├── io_lists/                    ← template + sample IO lists
├── generated/                   ← gitignored pipeline output
├── dist/
│   └── library_manifest.json    ← local fallback (primary: tia-knowledge Docker)
├── config.py                    ← path constants (reads config.toml)
└── config.toml                  ← TIA paths, knowledge repo + manifest URL
```

---

## Python Environment

- Python **3.12.x strictly** — siemens_tia_scripting is cp312 only
- Package manager: `uv`
- Wheel: `C:\Users\user015\Documents\109742322_TIA_Scripting_Python_CODE_V1_2_1\install\siemens_tia_scripting-1.2.1-cp312-cp312-win_amd64.whl`
- Import pattern: `import siemens_tia_scripting as ts`

---

## Manifest Source of Truth

Primary: `config.toml [knowledge].manifest_url` → tia-knowledge Docker HTTP API.
`pipeline/manifest_client.py` fetches from URL (5 s timeout), falls back to
`[knowledge].manifest_path` (filesystem), then `dist/library_manifest.json`.

```toml
[knowledge]
manifest_url  = "http://localhost:8080/api/manifest"
manifest_path = "../tia-knowledge/dist/library_manifest.json"
```

**Never edit `dist/library_manifest.json` manually** — it's produced by tia-knowledge.
To update: run `python scripts/ingest.py` in tia-knowledge, then rebuild Docker image.

---

## Data Flow

```
Plant 3D (P&ID) → SQL → plant.json  (colleague's extractor)
                              │
              library_manifest.json  (tia-knowledge Docker HTTP)
                              │
        ┌─────────────────────┼────────────────────────────┐
        ▼                     ▼                ▼            ▼
  io_list_gen           aml_check          code_gen      doc_gen/
  plant.json            plant.json +       plant.json +  acceptance_cert
  → xlsx               .aml → report      manifest →    (Excel, bilingual)
                                           .s7dcl + XML  spec.md, network.md
        └─────────────────────┼────────────────────────────┘
                              ▼
                   Web UI Orchestrator (FastAPI + React)
                              │
                   tia_import.py → TIA Portal COM
```

**Legacy path (still supported):**
```
Excel/CSV IO list → parse.py → list[Row] → resolve.py → generate.py → tia_import.py
```

**New primary path:**
```
plant.json → plant_model.py (PlantModel) → plant_model_to_rows() → [same generate.py]
                                         → io_list_gen.py → xlsx
                                         → render_docs.py → Markdown docs
                                         → acceptance_cert/bridge.py → AC xlsx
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

## Running Tools (CLI)

```bash
# IO list generation from plant.json
uv run python tools/io_list_gen.py --plant plant.json --output io_lists/out.xlsx

# AML sanity check
uv run python tools/aml_check.py --plant plant.json --aml io_lists/hw.aml

# Acceptance certificate (Excel, bilingual)
uv run python tools/doc_gen/acceptance_cert/bridge.py \
    --plant plant.json --output output/

# Software specification (Markdown)
uv run python tools/doc_gen/spec.py --plant plant.json --output docs/spec.md

# Code generation (legacy CLI, still works)
uv run python pipeline/generate.py --project my_project --eio io_lists/my_project.xlsx

# TIA import (full run)
uv run python pipeline/tia_import.py --project my_project \
    --hardware io_lists/my_project.aml \
    --create-project --try-instantiate --import-sources --compile
```

---

## plant.json Schema (v1.1.0)

Full JSON Schema: `schemas/plant.json`. Key shape:

```
project.name          string  ^[A-Za-z0-9_\-]+$  (TIA project folder name, no spaces)
project.areas[]                                   (CPU assignment is in IO list, NOT here)
  .name               string  (ISA area code; "" = root/no area grouping)
  .devices[]
    .tag              string  ^[A-Za-z0-9_]+$  (e.g. XV01)
    .udt              string | null  ^UDT_[A-Za-z0-9_]+$  (null = auto-detect)
    .signals[]
      .tag_name       string  (ISA-5.1: TR01.XV01.ZSL)
      .io_type        DI | DO | AI | AO
      .data_type      BOOL | INT | DINT | REAL | WORD
      .device_type    string  (ZSL, ZSH, XY, WT, ...)
      .device_n       string  (01, 01A, 01B, ...)
      .comment        string | null
    .child_devices[]  (one nesting level, e.g. Nolvac → XV01)
source.tool / .tool_version / .exported_at (ISO 8601 UTC)
```

**Separation of concerns:**
- `plant.json` — P&ID data only (devices, signals, areas, UDT hints)
- `IO list` — CPU assignment, JB index/address, tag table (engineer fills this)
- `AML` — PLC models, quantities, network architecture

**For the Plant 3D extractor (colleague):**
- `project.name` no spaces — used as TIA Portal folder name
- `area.name` use `""` for root instruments, never `null`
- Split ISA codes: `ZSL01` → `device_type="ZSL"`, `device_n="01"`; `XY01A` → type=`XY`, n=`01A`
- `device.udt`: set if Plant 3D lib annotation present; `null` = auto-detect from manifest
- `child_devices`: one level max only
- Do NOT include `address`, `tag_table`, or CPU info — those belong in the IO list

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
│   ├── IO_Map          Tags ↔ Plant signals
│   ├── FB_Calls        FB instance calls (VAR_IN_OUT) + HMI wiring per device
│   └── Instances/<Area>/
│       └── DB_<Area>.<Device>.s7dcl
└── 2 - Simulation/
    ├── Simulation      Sim FB calls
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

## Acceptance Certificate Tool

Standalone generator at `tools/doc_gen/acceptance_cert/` (ported from external project).
Produces bilingual EN/IT styled Excel checklists per project.

**14 component specs** (YAML): `bbu`, `transporter`, `filter`, `nol_vac`, `load_cells`,
`hoist`, `hoist_basic`, `minijet`, `splitter`, `diverter_valve`, `vibrator`,
`truck_loading`, `fluidizing_system`, `sorbent_injection`, `software`.

**4 blocks per component:** `hardware` (installation) → `presetting` (regulator settings)
→ `software` (PLC parameters) → `performance` (on-site results).

`bridge.py` maps plant.json UDTs/tags → component types, generates project YAML,
then calls `generate.py`.

UDT → component mapping:

| plant.json UDT / tag pattern | AC component type |
|------------------------------|-------------------|
| UDT_Filter_1_sleeve          | filter            |
| UDT_Filter_2_sleeves         | filter            |
| UDT_Nolvac                   | nol_vac           |
| UDT_Load_cells               | load_cells        |
| UDT_Pinch_diverter           | diverter_valve    |
| SB* tag pattern              | bbu               |
| P0* tag pattern              | transporter       |
| (always)                     | software          |

---

## Git Flow

| Branch | Purpose |
|--------|---------|
| `main` | Released state |
| `develop` | Integration |
| `feature/<name>` | Branched from `develop` |

Never commit directly to `main`.

---

## Roadmap

### Phase 1 — Foundation *(current: `feature/arch-overhaul`)*
- `schemas/plant.json` — freeze plant JSON schema v1.0.0
- `pipeline/plant_model.py` — PlantModel dataclasses + bridge functions
- `pipeline/manifest_client.py` — HTTP fetch + filesystem fallback
- `config.toml`: add `[knowledge].manifest_url`

### Phase 2 — Tools
- `tools/io_list_gen.py` — plant.json → xlsx
- `tools/aml_check.py` — plant.json + AML → validation report
- `tools/doc_gen/acceptance_cert/` — port existing AC generator + `bridge.py`
- `pipeline/render_docs.py` — YAML template → Markdown renderer
- `doc_templates/spec.yaml`, `network.yaml`

### Phase 3 — Web UI Orchestrator
- `app/routes/plant.py`, `io_list.py`, `aml_check.py`, `doc_gen.py`
- Refactor `state.py`, `files.py`, `devices.py`, `manifest.py`
- Frontend: Screen3IOList, Screen5DocGen (AC download), Screen6Run (renamed)

### Phase 4 — Code Gen Refinement
- `generate.py`: `generate_from_plant()` entry point (wraps bridge → existing logic)
- Template refinements from real-project feedback

### Phase 5 — Integration & Release
- End-to-end test with real plant.json from colleague's Plant 3D extractor
- tia-knowledge Docker API live integration
- Merge `feature/arch-overhaul` → `develop` → `main`
