"""
YAML template → Markdown document renderer.

Loads a doc_template/*.yaml, evaluates Jinja2 sections against plant.json + manifest,
writes a .md file.

Section types: paragraph | table | list | device_checklist | manifest_table

Usage:
    from pipeline.render_docs import render_document
    render_document(template_path, plant_dict, manifest_dict, output_path)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore[no-redef]

import yaml
from jinja2 import Environment, StrictUndefined


def render_document(
    template_path: Path,
    plant: dict,
    manifest: dict,
    output_path: Path,
    format: str = "markdown",
) -> None:
    """
    Render a YAML document template to Markdown.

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

    # Document title
    title = _render_str(tmpl.get("title", ""), ctx)
    lines.append(f"# {title}\n")

    subtitle = tmpl.get("subtitle")
    if subtitle:
        sub = _render_str(subtitle, ctx)
        if sub:
            lines.append(f"*{sub}*\n")

    revision_source = tmpl.get("revision_source", "today")
    rev = _get_revision(revision_source, plant)
    author = tmpl.get("author", "")
    if rev or author:
        lines.append(f"**Revision:** {rev}  |  **Author:** {author}\n")

    lines.append("---\n")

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

        lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ---------------------------------------------------------------------------
# Section renderers
# ---------------------------------------------------------------------------

def _render_table(columns: list[dict], rows: list[dict]) -> list[str]:
    if not columns:
        return []
    keys = [c["key"] for c in columns]
    labels = [c.get("label", c["key"]) for c in columns]
    aligns = [c.get("align", "left") for c in columns]

    lines: list[str] = []
    # Header
    lines.append("| " + " | ".join(labels) + " |")
    # Separator
    sep_cells = []
    for align in aligns:
        if align == "right":
            sep_cells.append("---:")
        elif align == "center":
            sep_cells.append(":---:")
        else:
            sep_cells.append("---")
    lines.append("| " + " | ".join(sep_cells) + " |")
    # Data rows
    for row in rows:
        cells = [str(row.get(k, "")) for k in keys]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    return [line + "\n" for line in lines]


def _render_checklist(section: dict, ctx: dict) -> list[str]:
    lines: list[str] = []
    condition_udt = section.get("condition_udt")
    item_templates: list[str] = section.get("items", [])
    per_device_heading = section.get("per_device_heading", "{{ area.name }}.{{ device.tag }}")
    level = section.get("heading_level", 3)
    hashes = "#" * level

    for cpu in ctx["plant"]["project"]["cpus"]:
        for area in cpu.get("areas", []):
            for device in area.get("devices", []):
                if condition_udt and device.get("udt") != condition_udt:
                    continue
                dev_ctx = {**ctx, "cpu": cpu, "area": area, "device": device}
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
