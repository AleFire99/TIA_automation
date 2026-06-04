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


def render_document(
    template_path: Path,
    plant: dict,
    manifest: dict,
    output_path: Path,
    format: str = "markdown",
) -> None:
    """
    Render a YAML document template to Markdown with pandoc-compatible YAML front-matter.

    Args:
        template_path: Path to doc_templates/*.yaml
        plant:         Parsed plant.json dict
        manifest:      Parsed library_manifest.json dict
        output_path:   Destination .md file
        format:        Currently only "markdown" is supported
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
    lang = tmpl.get("lang", "english")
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
    lines.append(f'lang: "{lang}"')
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
            lines.extend(_render_instrument_appendix(plant, manifest, section))

        lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ---------------------------------------------------------------------------
# Instrument appendix renderer
# ---------------------------------------------------------------------------

def _load_udt_descriptions() -> dict[str, dict]:
    """Load all UDT description YAMLs. Returns {udt_name: desc_dict}."""
    descs: dict[str, dict] = {}
    if not _UDT_DESC_DIR.exists():
        return descs
    for path in sorted(_UDT_DESC_DIR.glob("*.yaml")):
        with open(path, encoding="utf-8") as f:
            d = yaml.safe_load(f)
        if d and "udt" in d:
            descs[d["udt"]] = d
    return descs


def _render_instrument_appendix(plant: dict, manifest: dict, section: dict) -> list[str]:
    """Generate appendix sections — one per instrument category, subsection per UDT."""
    descs = _load_udt_descriptions()
    heading_level = section.get("heading_level", 1)

    # Collect devices per UDT across all areas
    devices_by_udt: dict[str, list[dict]] = {}
    for area in plant.get("project", {}).get("areas", []):
        area_name = area.get("name") or "(root)"
        for dev in area.get("devices", []):
            udt = dev.get("udt") or "(unknown)"
            if udt not in devices_by_udt:
                devices_by_udt[udt] = []
            # Collect signal types (device_type values)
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

    # Group UDTs by category using description files; unknown UDTs go to "Other"
    categories: dict[str, list[dict]] = {}
    cat_order: dict[str, int] = {}
    udt_order_map: dict[str, int] = {}

    for udt, devs in devices_by_udt.items():
        desc = descs.get(udt, {})
        cat = desc.get("category", "Other")
        cat_ord = desc.get("category_order", 99)
        udt_ord = desc.get("udt_order", 99)
        if cat not in categories:
            categories[cat] = []
            cat_order[cat] = cat_ord
        categories[cat].append({"udt": udt, "desc": desc, "devices": devs, "udt_order": udt_ord})
        udt_order_map[udt] = udt_ord

    sorted_cats = sorted(categories.keys(), key=lambda c: cat_order[c])

    lines: list[str] = []
    app_letters = iter(string.ascii_uppercase)

    cat_hashes = "#" * heading_level
    udt_hashes = "#" * (heading_level + 1)

    for cat in sorted_cats:
        letter = next(app_letters, "?")
        lines.append(f"{cat_hashes} Appendix {letter} — {cat}\n")

        udts_in_cat = sorted(categories[cat], key=lambda x: x["udt_order"])
        for entry in udts_in_cat:
            udt = entry["udt"]
            desc = entry["desc"]
            devs = entry["devices"]
            label = desc.get("label", udt)
            description = desc.get("description", "").strip()

            lines.append(f"{udt_hashes} {label} ({udt})\n")

            if description:
                lines.append(description + "\n")
            else:
                lines.append(f"*No description available for {udt}.*\n")

            lines.append(f"**Instances in this project ({len(devs)}):**\n")
            lines.extend(_render_table(
                [
                    {"key": "tag",         "label": "Tag"},
                    {"key": "area",        "label": "Area"},
                    {"key": "description", "label": "Description"},
                    {"key": "signals",     "label": "Signal Types"},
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
