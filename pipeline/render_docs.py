"""
YAML template → Markdown document renderer.

Loads a doc_template/*.yaml, evaluates Jinja2 sections against plant.json + manifest,
writes a .md file with pandoc-compatible YAML front-matter.

Section types: paragraph | table | list | device_checklist | manifest_table | instrument_appendix

Usage:
    from pipeline.render_docs import render_document
    render_document(template_path, plant_dict, manifest_dict, output_path)
"""

from __future__ import annotations

import json
import string
from pathlib import Path
from typing import Any

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore[no-redef]

import yaml
from jinja2 import Environment, StrictUndefined

_UDT_DESC_DIR = Path(__file__).parent.parent / "doc_templates" / "udt_descriptions"

_LANG_PANDOC = {"it": "italian", "en": "english"}

_STRINGS: dict[str, dict[str, str]] = {
    "it": {
        "appendix_prefix": "Appendice",
        "signals":         "Segnali di Controllo",
        "parameters":      "Parametri di Controllo",
        "states":          "Stati e Uscite",
        "state_diagram":   "Diagramma di Stato",
        "alarms":          "Allarmi",
        "causes_prefix":   "Possibili Cause",
        "instances":       "Istanze nel Progetto",
        "output":          "Output",
        "input":           "Input",
        "param_col":       "Parametro",
        "default_col":     "Default",
        "desc_col":        "Descrizione",
        "tag_col":         "Tag",
        "area_col":        "Area",
        "signals_col":     "Segnali",
        "title_col":       "Titolo",
        "condition_col":   "Condizione",
        "other_cat":       "Altro",
    },
    "en": {
        "appendix_prefix": "Appendix",
        "signals":         "Control Signals",
        "parameters":      "Control Parameters",
        "states":          "States and Outputs",
        "state_diagram":   "State Diagram",
        "alarms":          "Alarms",
        "causes_prefix":   "Possible Causes",
        "instances":       "Instances in this Project",
        "output":          "Output",
        "input":           "Input",
        "param_col":       "Parameter",
        "default_col":     "Default",
        "desc_col":        "Description",
        "tag_col":         "Tag",
        "area_col":        "Area",
        "signals_col":     "Signals",
        "title_col":       "Title",
        "condition_col":   "Condition",
        "other_cat":       "Other",
    },
}


def render_document(
    template_path: Path,
    plant: dict,
    manifest: dict,
    output_path: Path,
    format: str = "markdown",
    lang: str = "it",
) -> None:
    """
    Render a YAML document template to Markdown with pandoc-compatible YAML front-matter.

    Args:
        template_path: Path to doc_templates/*.yaml
        plant:         Parsed plant.json dict
        manifest:      Parsed library_manifest.json dict
        output_path:   Destination .md file
        format:        Currently only "markdown" is supported
        lang:          Language code: "it" (Italian, default) or "en" (English)
    """
    with open(template_path, encoding="utf-8") as f:
        tmpl = yaml.safe_load(f)

    ctx = {"plant": plant, "manifest": manifest, "source": plant.get("source", {})}

    lines: list[str] = []

    # ── Pandoc-compatible YAML front-matter ──────────────────────────────────
    title = _render_str(tmpl.get("title", ""), ctx)
    subtitle = _render_str(tmpl.get("subtitle", ""), ctx)
    author = tmpl.get("author", "")
    doc_code = _render_str(tmpl.get("doc_code", ""), ctx)
    company = _render_str(tmpl.get("company", ""), ctx)
    pandoc_lang = _LANG_PANDOC.get(lang, "italian")
    toc = tmpl.get("toc", False)

    revision_source = tmpl.get("revision_source", "today")
    rev = _get_revision(revision_source, plant)
    from datetime import date
    today = date.today().isoformat()

    lines.append("---")
    lines.append(f'title: "{_yaml_escape(title)}"')
    if subtitle:
        lines.append(f'subtitle: "{_yaml_escape(subtitle)}"')
    if doc_code:
        lines.append(f'doc_code: "{_yaml_escape(doc_code)}"')
    lines.append(f'revision: "{_yaml_escape(rev or today)}"')
    project_name = plant.get("project", {}).get("name", "")
    lines.append(f'project: "{_yaml_escape(project_name)}"')
    lines.append(f'date: "{today}"')
    lines.append(f'author: "{_yaml_escape(author)}"')
    if company:
        lines.append(f'company: "{_yaml_escape(company)}"')
    lines.append(f'lang: "{pandoc_lang}"')
    if toc:
        lines.append("toc: true")
    lines.append("---")
    lines.append("")

    for section in tmpl.get("sections", []):
        condition = section.get("condition")
        if condition and not _render_bool(condition, ctx):
            continue

        stype = section.get("type", "paragraph")
        heading = section.get("heading", "")
        level = section.get("heading_level", 2)
        hashes = "#" * level

        if heading:
            lines.append(f"{hashes} {heading}\n")

        if stype == "paragraph":
            content = _render_str(section.get("content", ""), ctx)
            lines.append(content.rstrip() + "\n")

        elif stype in ("table", "manifest_table"):
            rows = _eval_rows_expr(section.get("rows_expr", ""), ctx)
            columns = section.get("columns", [])
            lines.extend(_render_table(columns, rows))

        elif stype == "list":
            rows = _eval_rows_expr(section.get("items_expr", ""), ctx)
            style = section.get("style", "bullet")
            for i, item in enumerate(rows, 1):
                prefix = f"{i}." if style == "numbered" else "-"
                lines.append(f"{prefix} {item}\n")
            lines.append("")

        elif stype == "device_checklist":
            lines.extend(_render_checklist(section, ctx))

        elif stype == "instrument_appendix":
            lines.extend(_render_instrument_appendix(plant, manifest, section, lang=lang))

        lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ---------------------------------------------------------------------------
# Instrument appendix renderer
# ---------------------------------------------------------------------------

def _load_udt_descriptions(lang: str = "it") -> dict[str, dict]:
    """
    Load UDT description YAMLs for the given language.
    For lang='en', loads from udt_descriptions/en/ (falls back to root if missing).
    """
    descs: dict[str, dict] = {}
    if not _UDT_DESC_DIR.exists():
        return descs

    # Load base (Italian) descriptions first
    for path in sorted(_UDT_DESC_DIR.glob("*.yaml")):
        with open(path, encoding="utf-8") as f:
            d = yaml.safe_load(f)
        if d and "udt" in d:
            descs[d["udt"]] = d

    # Overlay language-specific descriptions if available
    if lang != "it":
        lang_dir = _UDT_DESC_DIR / lang
        if lang_dir.exists():
            for path in sorted(lang_dir.glob("*.yaml")):
                with open(path, encoding="utf-8") as f:
                    d = yaml.safe_load(f)
                if d and "udt" in d:
                    descs[d["udt"]] = d  # override with language-specific

    return descs


def _render_instrument_appendix(plant: dict, manifest: dict, section: dict, lang: str = "it") -> list[str]:
    """Generate structured appendix sections — one per instrument category, subsection per UDT."""
    descs = _load_udt_descriptions(lang=lang)
    S = _STRINGS.get(lang, _STRINGS["it"])
    heading_level = section.get("heading_level", 1)

    cat_hashes = "#" * heading_level
    udt_hashes = "#" * (heading_level + 1)
    sub_hashes = "#" * (heading_level + 2)

    # Collect devices per UDT across all areas
    devices_by_udt: dict[str, list[dict]] = {}
    for area in plant.get("project", {}).get("areas", []):
        area_name = area.get("name") or "(root)"
        for dev in area.get("devices", []):
            udt = dev.get("udt") or "(unknown)"
            if udt not in devices_by_udt:
                devices_by_udt[udt] = []
            sig_types: list[str] = []
            seen: set[str] = set()
            for sig in dev.get("signals", []):
                dt = sig.get("device_type", "")
                if dt and dt not in seen:
                    sig_types.append(dt)
                    seen.add(dt)
            devices_by_udt[udt].append({
                "tag": dev.get("tag", ""),
                "area": area_name,
                "description": dev.get("description") or "—",
                "signals": ", ".join(sig_types) if sig_types else "—",
            })

    if not devices_by_udt:
        return []

    # Group UDTs by category
    categories: dict[str, list[dict]] = {}
    cat_order: dict[str, int] = {}

    for udt, devs in devices_by_udt.items():
        desc = descs.get(udt, {})
        cat = desc.get("category", S["other_cat"])
        cat_ord = desc.get("category_order", 99)
        udt_ord = desc.get("udt_order", 99)
        if cat not in categories:
            categories[cat] = []
            cat_order[cat] = cat_ord
        categories[cat].append({"udt": udt, "desc": desc, "devices": devs, "udt_order": udt_ord})

    sorted_cats = sorted(categories.keys(), key=lambda c: cat_order[c])

    lines: list[str] = []
    app_letters = iter(string.ascii_uppercase)

    for cat in sorted_cats:
        letter = next(app_letters, "?")
        lines.append(f"{cat_hashes} {S['appendix_prefix']} {letter} — {cat}\n")

        udts_in_cat = sorted(categories[cat], key=lambda x: x["udt_order"])
        for udt_idx, entry in enumerate(udts_in_cat, 1):
            udt = entry["udt"]
            desc = entry["desc"]
            devs = entry["devices"]
            label = desc.get("label", udt)
            prefix = f"{letter}.{udt_idx}"

            lines.append(f"{udt_hashes} {prefix} {label} ({udt})\n")

            overview = desc.get("overview", "").strip()
            if overview:
                lines.append(overview + "\n")
            elif not desc.get("signals"):
                # Fallback for legacy description-only YAMLs
                old_desc = desc.get("description", "").strip()
                if old_desc:
                    lines.append(old_desc + "\n")
            lines.append("")

            # A.x.1 Control Signals / Segnali di Controllo
            signals = desc.get("signals", {})
            if signals:
                lines.append(f"{sub_hashes} {prefix}.1 {S['signals']}\n")
                outputs = signals.get("outputs", [])
                inputs = signals.get("inputs", [])
                if outputs:
                    lines.append(f"**{S['output']}**\n")
                    for sig in outputs:
                        tag = sig.get("tag", "")
                        sig_type = sig.get("type", S["output"])
                        sig_desc = sig.get("description", "")
                        lines.append(f"- **`{tag}`** *({sig_type})*: {sig_desc}")
                        if sig.get(True):   # YAML parses bare `true:` key as Python True
                            lines.append(f"  - `TRUE` — {sig[True]}")
                        if sig.get(False):  # YAML parses bare `false:` key as Python False
                            lines.append(f"  - `FALSE` — {sig[False]}")
                    lines.append("")
                if inputs:
                    lines.append(f"**{S['input']}**\n")
                    for sig in inputs:
                        tag = sig.get("tag", "")
                        sig_type = sig.get("type", S["input"])
                        sig_desc = sig.get("description", "")
                        lines.append(f"- **`{tag}`** *({sig_type})*: {sig_desc}")
                        if sig.get(True):
                            lines.append(f"  - `TRUE` — {sig[True]}")
                        if sig.get(False):
                            lines.append(f"  - `FALSE` — {sig[False]}")
                    lines.append("")

            # A.x.2 Control Parameters / Parametri di Controllo
            parameters = desc.get("parameters", [])
            if parameters:
                lines.append(f"{sub_hashes} {prefix}.2 {S['parameters']}\n")
                lines.extend(_render_table(
                    [
                        {"key": "name",        "label": S["param_col"]},
                        {"key": "default",     "label": S["default_col"]},
                        {"key": "description", "label": S["desc_col"]},
                    ],
                    parameters,
                ))

            # A.x.3 States and Outputs / Stati e Uscite
            states = desc.get("states", {})
            if states:
                lines.append(f"{sub_hashes} {prefix}.3 {S['states']}\n")
                headers = states.get("headers", [])
                rows_raw = states.get("rows", [])
                if headers and rows_raw:
                    cols = [{"key": str(i), "label": h} for i, h in enumerate(headers)]
                    rows_dicts = [{str(i): cell for i, cell in enumerate(row)} for row in rows_raw]
                    lines.extend(_render_table(cols, rows_dicts))

            # A.x.4 State Diagram / Diagramma di Stato
            state_diagram = desc.get("state_diagram", "").strip()
            if state_diagram:
                lines.append(f"{sub_hashes} {prefix}.4 {S['state_diagram']}\n")
                lines.append("```mermaid")
                for diag_line in state_diagram.splitlines():
                    lines.append(diag_line)
                lines.append("```")
                lines.append("")

            # A.x.5 Alarms / Allarmi
            alarms = desc.get("alarms", [])
            if alarms:
                lines.append(f"{sub_hashes} {prefix}.5 {S['alarms']}\n")
                lines.extend(_render_table(
                    [
                        {"key": "id",          "label": "ID"},
                        {"key": "title",       "label": S["title_col"]},
                        {"key": "condition",   "label": S["condition_col"]},
                        {"key": "description", "label": S["desc_col"]},
                    ],
                    alarms,
                ))
                # Per-alarm causes
                for alarm in alarms:
                    causes = alarm.get("causes", [])
                    if causes:
                        lines.append(f"**{S['causes_prefix']} — {alarm['id']} – {alarm.get('title', '')}**\n")
                        for cause in causes:
                            lines.append(f"- {cause}")
                        lines.append("")

            # A.x.6 Instances / Istanze nel Progetto
            lines.append(f"{sub_hashes} {prefix}.6 {S['instances']} ({len(devs)})\n")
            lines.extend(_render_table(
                [
                    {"key": "tag",         "label": S["tag_col"]},
                    {"key": "area",        "label": S["area_col"]},
                    {"key": "description", "label": S["desc_col"]},
                    {"key": "signals",     "label": S["signals_col"]},
                ],
                devs,
            ))

    return lines


# ---------------------------------------------------------------------------
# Section renderers
# ---------------------------------------------------------------------------

def _render_table(columns: list[dict], rows: list[dict]) -> list[str]:
    """Return table lines WITHOUT trailing newlines so join produces a compact block."""
    if not columns:
        return []
    keys = [c["key"] for c in columns]
    labels = [c.get("label", c["key"]) for c in columns]
    aligns = [c.get("align", "left") for c in columns]

    lines: list[str] = []
    lines.append("| " + " | ".join(labels) + " |")
    sep_cells = []
    for align in aligns:
        if align == "right":
            sep_cells.append("---:")
        elif align == "center":
            sep_cells.append(":---:")
        else:
            sep_cells.append("---")
    lines.append("| " + " | ".join(sep_cells) + " |")
    for row in rows:
        cells = [str(row.get(k, "")) for k in keys]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    return lines


def _render_checklist(section: dict, ctx: dict) -> list[str]:
    lines: list[str] = []
    condition_udt = section.get("condition_udt")
    item_templates: list[str] = section.get("items", [])
    per_device_heading = section.get("per_device_heading", "{{ area.name }}.{{ device.tag }}")
    level = section.get("heading_level", 3)
    hashes = "#" * level

    for area in ctx["plant"]["project"].get("areas", []):
        for device in area.get("devices", []):
            if condition_udt and device.get("udt") != condition_udt:
                continue
            dev_ctx = {**ctx, "area": area, "device": device}
            heading = _render_str(per_device_heading, dev_ctx)
            lines.append(f"{hashes} {heading}\n")
            for item_tmpl in item_templates:
                item = _render_str(item_tmpl, dev_ctx)
                lines.append(f"- [ ] {item}\n")
            lines.append("")
    return lines


# ---------------------------------------------------------------------------
# Jinja2 helpers
# ---------------------------------------------------------------------------

_ENV = Environment(undefined=StrictUndefined, extensions=["jinja2.ext.do"])
_ENV.filters["tojson"] = lambda v: json.dumps(v, ensure_ascii=False)


def _render_str(template: str, ctx: dict) -> str:
    try:
        return _ENV.from_string(template).render(**ctx)
    except Exception:
        return template


def _render_bool(template: str, ctx: dict) -> bool:
    rendered = _render_str(template, ctx).strip()
    return bool(rendered) and rendered.lower() not in ("false", "0", "none", "null", "")


def _eval_rows_expr(expr: str, ctx: dict) -> list:
    """
    Evaluate a Jinja2 rows_expr block.
    The template must render to a JSON array string (use {{ result | tojson }}).
    Falls back to treating result as a Python list repr.
    """
    if not expr:
        return []
    rendered = _render_str(expr.strip(), ctx).strip()
    if not rendered:
        return []
    try:
        return json.loads(rendered)
    except json.JSONDecodeError:
        import ast
        try:
            return ast.literal_eval(rendered)
        except Exception:
            return []


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_revision(revision_source: str, plant: dict) -> str:
    if revision_source == "plant_revision":
        return plant.get("project", {}).get("revision") or ""
    if revision_source == "today":
        from datetime import date
        return date.today().isoformat()
    return ""


def _yaml_escape(value: str) -> str:
    """Escape double-quotes for YAML front-matter string values."""
    return value.replace('"', '\\"')
