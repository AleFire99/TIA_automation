#!/usr/bin/env python3
"""generate.py - Compose a styled Excel acceptance certificate from a project config YAML.

Usage:
  python generate.py projects/my_project.yaml
  python generate.py projects/my_project.yaml --output output/my_project_AC.xlsx
  python generate.py projects/my_project.yaml --validate
"""

import sys
import html as _html
import shutil
import subprocess
import yaml
import argparse
import openpyxl
from pathlib import Path
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

_HERE          = Path(__file__).resolve().parent
SPECS_DIR = _HERE / "components" / "specs"
OUTPUT_DIR     = Path("output")

# ── Colours ──────────────────────────────────────────────────────────────────
C_SECTION    = "C00000"   # dark red   — area section header
C_COMPONENT  = "FFB3B3"   # medium red — component header within area
C_SUBSECTION = "FFD9D9"   # light red  — block subsection header (hw/settings/perf)
C_COL_HDR   = "FFEEED"   # very light red — column label row
C_WHITE      = "FFFFFF"
C_ALT        = "FFF8F8"   # alternating data row tint
C_ACCENT     = "7B0C0C"   # dark red accent — fonts

# ── Block definitions (fixed 4 per component) ────────────────────────────────
BLOCKS = [
    ("hardware",    {"EN": "Hardware Checks",        "IT": "Verifiche Hardware"}),
    ("presetting",  {"EN": "Instrument Presettings", "IT": "Pre-impostazioni Strumenti"}),
    ("software",    {"EN": "Software Settings",      "IT": "Parametri Software"}),
    ("performance", {"EN": "Performance Tests",      "IT": "Test di Prestazione"}),
]

# ── Column layout ─────────────────────────────────────────────────────────────
# Each tuple: (0-based index, Excel letter, width, {lang: label})
COLS = [
    (0, "A",  6,  {"EN": "#",           "IT": "#"}),
    (1, "B", 52,  {"EN": "ITEM",        "IT": "VOCE"}),
    (2, "C", 16,  {"EN": "Tag",         "IT": "Tag"}),
    (3, "D", 13,  {"EN": "PRESETTING",  "IT": "PREIMPOSTAZIONE"}),
    (4, "E",  8,  {"EN": "Unit",        "IT": "Unità"}),
    (5, "F", 13,  {"EN": "ON FIELD",    "IT": "SUL CAMPO"}),
    (6, "G",  8,  {"EN": "Unit",        "IT": "Unità"}),
    (7, "H",  9,  {"EN": "VERIFIED",    "IT": "VERIFICATO"}),
]
N = len(COLS)   # number of columns

# ── Unit translations ─────────────────────────────────────────────────────────
UNIT_TRANSLATIONS = {
    "IT": {
        "Turns": "Giri",
        "cycles": "cicli",
    }
}


# ── Style helpers ─────────────────────────────────────────────────────────────

def _fill(hex_colour: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex_colour)


def _font(bold=False, colour="000000", size=10) -> Font:
    return Font(bold=bold, color=colour, size=size, name="Calibri")


def _thin_border() -> Border:
    s = Side(style="thin", color="AAAAAA")
    return Border(left=s, right=s, top=s, bottom=s)


def _align(h="left", wrap=True) -> Alignment:
    return Alignment(horizontal=h, vertical="center", wrap_text=wrap)


def _merge_row(ws, row: int, fill_hex: str):
    """Apply fill to all cells in a merged row."""
    for col in range(1, N + 1):
        ws.cell(row=row, column=col).fill = _fill(fill_hex)


# ── Row writers ───────────────────────────────────────────────────────────────

def write_section_header(ws, row: int, number: str, title: str):
    ws.row_dimensions[row].height = 18
    _merge_row(ws, row, C_SECTION)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=N)
    cell = ws.cell(row=row, column=1, value=f"{number}   {title.upper()}")
    cell.font      = _font(bold=True, colour=C_WHITE, size=11)
    cell.alignment = _align(h="left", wrap=False)


def write_component_header(ws, row: int, number: str, title: str):
    ws.row_dimensions[row].height = 16
    _merge_row(ws, row, C_COMPONENT)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=N)
    cell = ws.cell(row=row, column=1, value=f"{number}  {title}")
    cell.font      = _font(bold=True, colour=C_ACCENT, size=11)
    cell.alignment = _align(h="left", wrap=False)


def write_subsection_header(ws, row: int, number: str, title: str):
    ws.row_dimensions[row].height = 14
    _merge_row(ws, row, C_SUBSECTION)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=N)
    cell = ws.cell(row=row, column=1, value=f"{number}  {title}")
    cell.font      = _font(bold=True, colour=C_ACCENT, size=10)
    cell.alignment = _align(h="left", wrap=False)


def write_inner_subsection(ws, row: int, title: str):
    """Visual-only inner grouping header within a block (no number change)."""
    ws.row_dimensions[row].height = 13
    _merge_row(ws, row, C_COL_HDR)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=N)
    cell = ws.cell(row=row, column=1, value=f"  — {title}")
    cell.font      = _font(bold=True, colour=C_ACCENT, size=9)
    cell.alignment = _align(h="left", wrap=False)


def write_col_header_row(ws, row: int, lang: str = "EN"):
    ws.row_dimensions[row].height = 13
    for (idx, _, _, labels) in COLS:
        label = labels.get(lang, labels["EN"])
        cell          = ws.cell(row=row, column=idx + 1, value=label if label != "#" else "")
        cell.font     = _font(bold=True, colour=C_ACCENT, size=9)
        cell.fill     = _fill(C_COL_HDR)
        cell.border   = _thin_border()
        cell.alignment = _align(h="center", wrap=False)


def write_data_row(ws, row: int, number: str, description: str,
                   tag: str, preset_val: str, preset_unit: str,
                   onfield_unit: str, alt: bool):
    ws.row_dimensions[row].height = 13
    bg     = _fill(C_ALT if alt else C_WHITE)
    border = _thin_border()

    data = [number, description, tag, preset_val, preset_unit, "", onfield_unit, ""]
    for col_idx, val in enumerate(data):
        cell           = ws.cell(row=row, column=col_idx + 1, value=val or None)
        cell.fill      = bg
        cell.border    = border
        cell.font      = _font()
        cell.alignment = (_align(h="left", wrap=True)
                          if col_idx == 1
                          else _align(h="center", wrap=False))


def write_separator(ws, row: int):
    ws.row_dimensions[row].height = 4
    for col in range(1, N + 1):
        ws.cell(row=row, column=col).fill = _fill(C_WHITE)


# ── Param substitution ────────────────────────────────────────────────────────

def sub(text: str, params: dict) -> str:
    """Replace {placeholder} tokens with values from params dict."""
    if not text:
        return ""
    for k, v in params.items():
        text = text.replace(f"{{{k}}}", str(v))
    return text


# ── Spec & config loading ─────────────────────────────────────────────────────

def load_spec(component_type: str) -> dict:
    path = SPECS_DIR / f"{component_type}.yaml"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f)
    available = [p.stem for p in SPECS_DIR.glob("*.yaml")]
    raise FileNotFoundError(
        f"Spec not found for '{component_type}'\n"
        f"Available: {available}"
    )


# ── Component block builder ───────────────────────────────────────────────────

def build_component_blocks(spec: dict, comp_cfg: dict, language: str) -> dict:
    """Instantiate a component spec with concrete param values.
    Returns dict with keys: title, hardware, settings, performance
    (each a list of processed row dicts).
    """
    # Build param map: spec defaults ← instance overrides
    params: dict[str, str] = {}
    for p in spec.get("params", []):
        params[p["name"]] = str(p.get("default", ""))
    params.update({k: str(v) for k, v in comp_cfg.get("params", {}).items()})
    for key in ("instance_id", "tag_prefix"):
        if key in comp_cfg:
            params[key] = str(comp_cfg[key])

    lang    = language.lower()
    txt_key = f"text_{lang}"
    ttl_key = f"title_{lang}"

    title = sub(spec.get(ttl_key) or spec.get("title_en", spec["component_id"]), params)

    def process_rows(raw_rows: list) -> list:
        result = []
        for r in raw_rows:
            rtype = r.get("type", "check")
            if rtype == "separator":
                result.append({"type": "separator"})
            elif rtype == "subsection":
                t = sub(r.get(ttl_key) or r.get("title_en", ""), params)
                result.append({"type": "subsection", "title": t})
            else:  # check / setting / performance
                text = sub(r.get(txt_key) or r.get("text_en", ""), params)
                resolved_tag = sub(r.get("tag", ""), params)
                if "tag" in r and resolved_tag == "":
                    continue  # optional row — param resolved to empty, skip
                unit_map = UNIT_TRANSLATIONS.get(language.upper(), {})
                def _translate_unit(u):
                    u = sub(str(u), params)
                    return unit_map.get(u, u)
                result.append({
                    "type":         rtype,
                    "description":  text,
                    "tag":          resolved_tag,
                    "preset_value": sub(str(r.get("preset_value", "")), params),
                    "preset_unit":  _translate_unit(r.get("preset_unit", "")),
                    "onfield_unit": _translate_unit(r.get("onfield_unit", "")),
                })
        return result

    return {
        "title":       title,
        "hardware":    process_rows(spec.get("hardware",    {}).get("rows", [])),
        "presetting":  process_rows(spec.get("presetting",  {}).get("rows", [])),
        "software":    process_rows(spec.get("software",    {}).get("rows", [])),
        "performance": process_rows(spec.get("performance", {}).get("rows", [])),
    }


# ── Sheet writer ─────────────────────────────────────────────────────────────

def _write_sheet(wb, sheet_name: str, config: dict, areas: list[dict], lang: str):
    """Write one language version into a new sheet of wb."""
    ws = wb.create_sheet(title=sheet_name)

    # Column widths
    for (_, letter, width, _) in COLS:
        ws.column_dimensions[letter].width = width

    # ── Project header block ──────────────────────────────────────────────────
    proj = config.get("project", {})
    header_fields = [
        ("Project #",  proj.get("number", "")),
        ("Customer",   proj.get("customer", "")),
        ("System",     proj.get("system", "")),
        ("Date",       proj.get("date", "")),
    ]
    for hrow, (label, val) in enumerate(header_fields, start=1):
        ws.row_dimensions[hrow].height = 14
        lc           = ws.cell(row=hrow, column=1, value=label)
        lc.font      = _font(bold=True)
        lc.alignment = _align()
        vc           = ws.cell(row=hrow, column=2, value=val)
        vc.font      = _font()
        vc.alignment = _align()
        ws.merge_cells(start_row=hrow, start_column=2, end_row=hrow, end_column=N)

    ws.freeze_panes = "A6"

    cur = len(header_fields) + 2

    # ── Areas ─────────────────────────────────────────────────────────────────
    for area in areas:
        sec = str(area["section"])
        write_section_header(ws, cur, f"{sec}.", area["title"])
        cur += 1

        for ci, comp in enumerate(area["components"], start=1):
            comp_label = f"{sec}.{ci}."
            write_component_header(ws, cur, comp_label, comp["title"])
            cur += 1

            bi = 0
            for block_key, block_titles in BLOCKS:
                if not comp[block_key]:
                    continue
                bi += 1
                block_title = block_titles.get(lang, block_titles["EN"])
                block_label = f"{sec}.{ci}.{bi}."
                write_subsection_header(ws, cur, block_label, block_title)
                cur += 1
                write_col_header_row(ws, cur, lang)
                cur += 1

                item_ctr = 0
                alt      = False

                for r in comp[block_key]:
                    rtype = r.get("type")

                    if rtype == "separator":
                        write_separator(ws, cur)
                        cur += 1
                        continue

                    if rtype == "subsection":
                        write_inner_subsection(ws, cur, r["title"])
                        cur += 1
                        continue

                    item_ctr += 1
                    num = f"{block_label}{item_ctr}."

                    write_data_row(
                        ws, cur, num,
                        description  = r.get("description", ""),
                        tag          = r.get("tag", ""),
                        preset_val   = r.get("preset_value", ""),
                        preset_unit  = r.get("preset_unit", ""),
                        onfield_unit = r.get("onfield_unit", ""),
                        alt          = alt,
                    )
                    cur += 1
                    alt = not alt

    # ── Page setup ────────────────────────────────────────────────────────────
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize   = 9
    ws.page_setup.fitToPage   = True
    ws.page_setup.fitToWidth  = 1
    ws.page_setup.fitToHeight = 0


def _build_areas(config: dict, language: str) -> list[dict]:
    """Build area/component data for the given language."""
    lang_lower = language.lower()
    built: list[dict] = []
    for area_cfg in config.get("areas", []):
        comps = []
        for comp_cfg in area_cfg.get("components", []):
            spec   = load_spec(comp_cfg["type"])
            blocks = build_component_blocks(spec, comp_cfg, language)
            comps.append(blocks)

        title = (area_cfg.get(f"title_{lang_lower}")
                 or area_cfg.get("title_en", area_cfg.get("area_id", "")))
        built.append({
            "section":    area_cfg["section"],
            "area_id":    area_cfg.get("area_id", ""),
            "title":      title,
            "components": comps,
        })
    built.sort(key=lambda a: a["section"])
    return built


# ── Excel writer ──────────────────────────────────────────────────────────────

def write_excel(config: dict, out_path: Path):
    """Write acceptance certificate: Sheet 1 = Italian, Sheet 2 = English."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)   # drop default empty sheet

    it_areas = _build_areas(config, "IT")
    _write_sheet(wb, "Italian", config, it_areas, "IT")

    en_areas = _build_areas(config, "EN")
    _write_sheet(wb, "English", config, en_areas, "EN")

    wb.active = wb.worksheets[0]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)


# ── PDF writer ───────────────────────────────────────────────────────────────

def write_pdf(config: dict, out_path: Path):
    """Write acceptance certificate as PDF via pandoc + xelatex (English)."""
    import shutil
    import subprocess
    import tempfile
    if not shutil.which("pandoc"):
        raise RuntimeError("pandoc not found — install from https://pandoc.org")
    en_areas = _build_areas(config, "EN")
    with tempfile.NamedTemporaryFile(suffix=".md", delete=False, mode="w", encoding="utf-8") as f:
        md_path = Path(f.name)
    try:
        write_md(config, en_areas, md_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            [
                "pandoc", str(md_path),
                "--output", str(out_path),
                "--pdf-engine", "xelatex",
                "--variable", "geometry:landscape,a4paper,top=12mm,bottom=12mm,left=10mm,right=10mm",
                "--variable", "fontsize=8pt",
                "--variable", "mainfont=Calibri",
                "--columns=120",
            ],
            capture_output=True,
        )
        if result.returncode != 0:
            stderr = result.stderr.decode("utf-8", errors="replace")
            raise RuntimeError(f"pandoc failed (exit {result.returncode}):\n{stderr}")
    finally:
        md_path.unlink(missing_ok=True)


# ── HTML writer ──────────────────────────────────────────────────────────────

_HTML_CSS = """
@page { size: A4 landscape; margin: 15mm 12mm; }
* { box-sizing: border-box; }
body { font-family: Calibri, Arial, sans-serif; font-size: 9pt; color: #000; margin: 0; padding: 0; }
h1.doc-title { font-size: 14pt; color: #7B0C0C; margin: 0 0 6px 0; }
table.proj-info { border-collapse: collapse; margin-bottom: 10px; }
table.proj-info th { font-weight: bold; text-align: left; padding: 1px 12px 1px 0; min-width: 80px; font-size: 9pt; border: none; }
table.proj-info td { padding: 1px 0; font-size: 9pt; border: none; }
.area + .area { break-before: page; page-break-before: always; }
.section-hdr { background: #C00000; color: white; font-weight: bold; font-size: 11pt; padding: 4px 8px; margin-bottom: 3px; }
.component-hdr { background: #FFB3B3; color: #7B0C0C; font-weight: bold; font-size: 10pt; padding: 3px 8px; margin-top: 5px; margin-bottom: 1px; }
.block-hdr { background: #FFD9D9; color: #7B0C0C; font-weight: bold; font-size: 9pt; padding: 2px 8px; }
table.dt { border-collapse: collapse; width: 100%; margin-bottom: 4px; table-layout: fixed; }
table.dt col.c0 { width:  5%; }
table.dt col.c1 { width: 43%; }
table.dt col.c2 { width: 12%; }
table.dt col.c3 { width: 10%; }
table.dt col.c4 { width:  6%; }
table.dt col.c5 { width: 10%; }
table.dt col.c6 { width:  6%; }
table.dt col.c7 { width:  8%; }
table.dt td, table.dt th { border: 1px solid #AAA; padding: 2px 4px; vertical-align: middle; overflow-wrap: break-word; }
tr.ch th { background: #FFEEED; color: #7B0C0C; font-weight: bold; font-size: 8pt; text-align: center; }
tr.is td { background: #FFEEED; color: #7B0C0C; font-weight: bold; font-size: 8pt; padding: 1px 8px; border: 1px solid #AAA; }
tr.dr td { background: white; }
tr.dr.alt td { background: #FFF8F8; }
tr.dr td.num { text-align: center; font-size: 8pt; white-space: nowrap; }
tr.dr td.desc { text-align: left; }
tr.dr td.ctr { text-align: center; white-space: nowrap; }
tr.sep td { height: 3px; border: none !important; background: white; padding: 0; }
.signatures { margin-top: 20px; }
.signatures h3 { color: #7B0C0C; font-size: 10pt; margin-bottom: 12px; }
table.sig { border-collapse: collapse; width: 100%; }
table.sig td { border: none; padding: 4px 24px 4px 0; vertical-align: top; width: 50%; }
.sig-line { border-top: 1px solid #000; margin-top: 28px; padding-top: 3px; font-size: 8pt; color: #555; }
"""

_COL_CLASSES = ["c0", "c1", "c2", "c3", "c4", "c5", "c6", "c7"]
_COL_HEADERS  = ["#", "ITEM", "Tag", "PRESETTING", "Unit", "ON FIELD", "Unit", "VERIFIED"]


def write_html(config: dict, areas: list[dict], out_path: Path):
    """Write a print-optimised HTML acceptance certificate (English)."""
    H    = _html.escape
    proj = config.get("project", {})

    lines = [
        "<!DOCTYPE html>",
        '<html lang="en"><head>',
        '<meta charset="utf-8">',
        f'<title>Acceptance Certificate — {H(proj.get("number", ""))}</title>',
        f"<style>{_HTML_CSS}</style>",
        "</head><body>",
        # ── project header ──────────────────────────────────────────────────
        '<div class="proj-header">',
        '<h1 class="doc-title">ACCEPTANCE CERTIFICATE</h1>',
        '<table class="proj-info">',
    ]
    for label, val in [
        ("Project #", proj.get("number", "")),
        ("Customer",  proj.get("customer", "")),
        ("System",    proj.get("system", "")),
        ("Date",      proj.get("date", "")),
    ]:
        lines.append(f'  <tr><th>{H(label)}</th><td>{H(str(val))}</td></tr>')
    lines += ["</table>", "</div>"]

    colgroup = "<colgroup>" + "".join(
        f'<col class="{c}">' for c in _COL_CLASSES
    ) + "</colgroup>"
    col_hdr_row = '<tr class="ch">' + "".join(
        f"<th>{H(h)}</th>" for h in _COL_HEADERS
    ) + "</tr>"

    for area in areas:
        sec = str(area["section"])
        lines.append('<div class="area">')
        lines.append(f'<div class="section-hdr">{H(sec)}.&nbsp;&nbsp;&nbsp;{H(area["title"].upper())}</div>')

        for ci, comp in enumerate(area["components"], 1):
            comp_label = f"{sec}.{ci}."
            lines.append(f'<div class="component-hdr">{H(comp_label)}&nbsp;&nbsp;{H(comp["title"])}</div>')

            bi = 0
            for block_key, block_title in [
                ("hardware",    "Hardware Checks"),
                ("presetting",  "Instrument Presettings"),
                ("software",    "Software Settings"),
                ("performance", "Performance Tests"),
            ]:
                rows = comp[block_key]
                if not rows:
                    continue
                bi += 1
                block_label = f"{sec}.{ci}.{bi}."
                lines.append(f'<div class="block-hdr">{H(block_label)}&nbsp;&nbsp;{H(block_title)}</div>')
                lines += [f'<table class="dt">', colgroup,
                          "<thead>", col_hdr_row, "</thead>", "<tbody>"]

                item_ctr = 0
                alt      = False
                for r in rows:
                    rtype = r.get("type")
                    if rtype == "separator":
                        lines.append('<tr class="sep"><td colspan="8"></td></tr>')
                        continue
                    if rtype == "subsection":
                        lines.append(f'<tr class="is"><td colspan="8">&nbsp;&nbsp;—&nbsp;{H(r["title"])}</td></tr>')
                        continue
                    item_ctr += 1
                    num_str  = f"{block_label}{item_ctr}."
                    desc     = r.get("description", "") or ""
                    prefix   = "☐ " if rtype == "check" else ""
                    tag      = r.get("tag",          "") or ""
                    pval     = r.get("preset_value", "") or ""
                    punit    = r.get("preset_unit",  "") or ""
                    ounit    = r.get("onfield_unit", "") or ""
                    alt_cls  = " alt" if alt else ""
                    lines += [
                        f'<tr class="dr{alt_cls}">',
                        f'  <td class="num">{H(num_str)}</td>',
                        f'  <td class="desc">{prefix}{H(desc)}</td>',
                        f'  <td class="ctr">{H(tag)}</td>',
                        f'  <td class="ctr">{H(pval)}</td>',
                        f'  <td class="ctr">{H(punit)}</td>',
                        f'  <td class="ctr"></td>',
                        f'  <td class="ctr">{H(ounit)}</td>',
                        f'  <td class="ctr"></td>',
                        "</tr>",
                    ]
                    alt = not alt

                lines += ["</tbody>", "</table>"]

        lines.append("</div>")  # .area

    # ── signature block ──────────────────────────────────────────────────────
    lines += [
        '<div class="signatures">',
        "<h3>Sign-off</h3>",
        '<table class="sig"><tr>',
        '  <td><div class="sig-line">Customer representative'
        "<br>Name: &nbsp;____________________ &nbsp;&nbsp; Signature: &nbsp;____________________</div></td>",
        '  <td><div class="sig-line">NTE engineer'
        "<br>Name: &nbsp;____________________ &nbsp;&nbsp; Signature: &nbsp;____________________</div></td>",
        "</tr></table>",
        "</div>",
        "</body></html>",
    ]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


# ── Markdown writer ───────────────────────────────────────────────────────────

_MD_COL_HDR = "| # | ITEM | Tag | PRESETTING | Unit | ON FIELD | Unit | VERIFIED |"
# Dash counts proportional to column widths [5,42,12,10,6,10,6,8]
_MD_COL_SEP = "|:-----|:--------------------------------------------|:------------|:----------|:-----|:----------|:-----|:--------|"

_BLOCK_TITLES_EN = {
    "hardware":    "Hardware Checks",
    "presetting":  "Instrument Presettings",
    "software":    "Software Settings",
    "performance": "Performance Tests",
}


def _md_cell(text: str) -> str:
    """Escape pipe and backslash for use inside a Markdown table cell."""
    return (text or "").replace("\\", "\\\\").replace("|", "\\|")


def write_md(config: dict, areas: list[dict], out_path: Path):
    """Write pandoc-flavoured Markdown acceptance certificate (English)."""
    proj = config.get("project", {})

    lines: list[str] = [
        "---",
        f'title: "ACCEPTANCE CERTIFICATE"',
        f'project: "{proj.get("number", "")}"',
        f'customer: "{proj.get("customer", "")}"',
        f'system: "{proj.get("system", "")}"',
        f'date: "{proj.get("date", "")}"',
        "---",
        "",
    ]

    def flush_table(pending: list[str]) -> list[str]:
        if not pending:
            return []
        return [_MD_COL_HDR, _MD_COL_SEP] + pending + [""]

    for area in areas:
        sec = str(area["section"])
        lines.append(f'# {sec}.   {area["title"].upper()}')
        lines.append("")

        for ci, comp in enumerate(area["components"], 1):
            comp_label = f"{sec}.{ci}."
            lines.append(f'## {comp_label}  {comp["title"]}')
            lines.append("")

            bi = 0
            for block_key, block_title in _BLOCK_TITLES_EN.items():
                rows = comp[block_key]
                if not rows:
                    continue
                bi += 1
                block_label = f"{sec}.{ci}.{bi}."
                lines.append(f'### {block_label}  {block_title}')
                lines.append("")

                item_ctr    = 0
                pending_rows: list[str] = []

                for r in rows:
                    rtype = r.get("type")
                    if rtype == "separator":
                        continue
                    if rtype == "subsection":
                        lines.extend(flush_table(pending_rows))
                        pending_rows = []
                        lines.append(f'**— {_md_cell(r["title"])}**')
                        lines.append("")
                        continue

                    item_ctr += 1
                    num_str  = f"{block_label}{item_ctr}."
                    desc     = r.get("description", "") or ""
                    prefix   = "☐ " if rtype == "check" else ""
                    tag      = r.get("tag",          "") or ""
                    pval     = r.get("preset_value", "") or ""
                    punit    = r.get("preset_unit",  "") or ""
                    ounit    = r.get("onfield_unit", "") or ""
                    pending_rows.append(
                        f"| {_md_cell(num_str)} "
                        f"| {prefix}{_md_cell(desc)} "
                        f"| {_md_cell(tag)} "
                        f"| {_md_cell(pval)} "
                        f"| {_md_cell(punit)} "
                        f"|  "
                        f"| {_md_cell(ounit)} "
                        f"|  |"
                    )

                lines.extend(flush_table(pending_rows))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


# ── Pandoc runner ─────────────────────────────────────────────────────────────

_PANDOC_TEMPLATE = Path("templates/pandoc/ac.tex")


def _run_pandoc(md_path: Path, pdf_path: Path):
    if not shutil.which("pandoc"):
        print("Error: pandoc not found.")
        print("  Install: https://pandoc.org/installing.html")
        print("  Also install MiKTeX or TeX Live for xelatex.")
        sys.exit(1)
    if not _PANDOC_TEMPLATE.exists():
        print(f"Error: LaTeX template not found: {_PANDOC_TEMPLATE}")
        sys.exit(1)
    cmd = [
        "pandoc", str(md_path),
        "--template", str(_PANDOC_TEMPLATE),
        "--pdf-engine", "xelatex",
        "--columns=120",
        "-o", str(pdf_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print("Pandoc/xelatex error:\n" + result.stderr)
        sys.exit(1)


# ── Validation ────────────────────────────────────────────────────────────────

def validate(config: dict) -> list[str]:
    errors = []

    if "components" in config and "areas" not in config:
        errors.append(
            "Old-format config detected: top-level 'components:' key found. "
            "Migrate to 'areas:' format — see example_project.yaml."
        )
        return errors

    areas = config.get("areas", [])
    if not areas:
        errors.append("No areas defined under 'areas:'")
        return errors

    for i, area in enumerate(areas):
        aid = area.get("area_id", f"[{i}]")
        if "section" not in area:
            errors.append(f"Area '{aid}': missing 'section'")
        title_en = area.get("title_en") or area.get("title_it")
        if not title_en:
            errors.append(f"Area '{aid}': missing 'title_en' or 'title_it'")
        comps = area.get("components", [])
        if not comps:
            errors.append(f"Area '{aid}': empty 'components' list")
            continue
        for j, comp in enumerate(comps):
            ctype = comp.get("type")
            if not ctype:
                errors.append(f"Area '{aid}' component [{j}]: missing 'type'")
                continue
            spec_found = (SPECS_DIR / f"{ctype}.yaml").exists()
            if not spec_found:
                errors.append(f"Area '{aid}' component [{j}] type='{ctype}': spec not found")

    return errors


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Generate acceptance certificate from project config YAML"
    )
    parser.add_argument("config",    help="Path to project config YAML")
    parser.add_argument("--output",  help="Output path (default: output/<number>_AC.<ext>)")
    parser.add_argument("--validate", action="store_true", help="Validate config only, no output")
    parser.add_argument("--format",  choices=["excel", "html", "md", "pdf"], default="excel",
                        help="Output format: excel (default), html, md (Markdown), pdf (via pandoc+xelatex)")
    args = parser.parse_args()

    cfg_path = Path(args.config)
    if not cfg_path.exists():
        print(f"Error: config file not found: {cfg_path}")
        sys.exit(1)

    with open(cfg_path, encoding="utf-8") as f:
        config = yaml.safe_load(f)

    errors = validate(config)
    if errors:
        print("Config errors:")
        for e in errors:
            print(f"  ✗ {e}")
        sys.exit(1)

    if args.validate:
        print("Config is valid")
        sys.exit(0)

    proj_num = config.get("project", {}).get("number", "project")
    fmt      = args.format

    OUTPUT_DIR.mkdir(exist_ok=True)

    if fmt == "excel":
        out_path = Path(args.output) if args.output else OUTPUT_DIR / f"{proj_num}_AC.xlsx"
        write_excel(config, out_path)
        print(f"Generated: {out_path}")

    elif fmt == "html":
        out_path = Path(args.output) if args.output else OUTPUT_DIR / f"{proj_num}_AC.html"
        en_areas = _build_areas(config, "EN")
        write_html(config, en_areas, out_path)
        print(f"Generated: {out_path}")

    elif fmt == "md":
        out_path = Path(args.output) if args.output else OUTPUT_DIR / f"{proj_num}_AC.md"
        en_areas = _build_areas(config, "EN")
        write_md(config, en_areas, out_path)
        print(f"Generated: {out_path}")

    elif fmt == "pdf":
        md_path  = OUTPUT_DIR / f"{proj_num}_AC.md"
        pdf_path = Path(args.output) if args.output else OUTPUT_DIR / f"{proj_num}_AC.pdf"
        en_areas = _build_areas(config, "EN")
        write_md(config, en_areas, md_path)
        _run_pandoc(md_path, pdf_path)
        print(f"Generated: {pdf_path}")


if __name__ == "__main__":
    main()
