"""
Fetch library_manifest.json from tia-knowledge Docker HTTP API or filesystem.

Priority:
  1. config.toml [knowledge].manifest_url  (HTTP, 5 s timeout)
  2. config.toml [knowledge].manifest_path (filesystem)
  3. dist/library_manifest.json            (bundled fallback)

Returns empty manifest dict with warning on total failure — never raises.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)

_FALLBACK = Path(__file__).resolve().parent.parent / "dist" / "library_manifest.json"
_EMPTY_MANIFEST: dict = {"manifest_version": "0.0.0", "udts": {}, "fbs": {}}


def fetch_manifest(url: str | None = None, fallback: Path | None = None) -> dict:
    """
    Fetch the library manifest.

    Args:
        url:      HTTP endpoint (e.g. "http://localhost:8080/api/manifest").
                  Pass None to skip HTTP and go straight to filesystem.
        fallback: Filesystem path. Pass None to use the bundled dist/ copy.

    Returns:
        Parsed manifest dict. Never raises — returns empty manifest on failure.
    """
    if url:
        result = _try_http(url)
        if result is not None:
            return result

    fs_path = fallback or _FALLBACK
    result = _try_file(fs_path)
    if result is not None:
        return result

    log.warning("manifest_client: all sources failed — returning empty manifest")
    return dict(_EMPTY_MANIFEST)


def _try_http(url: str) -> dict | None:
    try:
        import httpx
        resp = httpx.get(url, timeout=5.0)
        resp.raise_for_status()
        data = resp.json()
        log.info("manifest_client: loaded from HTTP %s", url)
        return data
    except ImportError:
        log.debug("manifest_client: httpx not installed — skipping HTTP fetch")
        return None
    except Exception as exc:
        log.warning("manifest_client: HTTP fetch failed (%s): %s", url, exc)
        return None


def _try_file(path: Path) -> dict | None:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        log.info("manifest_client: loaded from file %s", path)
        return data
    except FileNotFoundError:
        log.warning("manifest_client: file not found: %s", path)
        return None
    except Exception as exc:
        log.warning("manifest_client: file read failed (%s): %s", path, exc)
        return None


def fetch_manifest_from_config() -> dict:
    """Convenience wrapper that reads URL and path from config.toml."""
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib  # type: ignore[no-redef]

    config_path = Path(__file__).resolve().parent.parent / "config.toml"
    url: str | None = None
    fs_path: Path | None = None

    try:
        with open(config_path, "rb") as f:
            cfg = tomllib.load(f)
        knowledge = cfg.get("knowledge", {})
        raw_url = knowledge.get("manifest_url", "").strip()
        if raw_url:
            url = raw_url
        raw_path = knowledge.get("manifest_path", "").strip()
        if raw_path:
            p = Path(raw_path)
            fs_path = p if p.is_absolute() else (config_path.parent / p).resolve()
    except Exception as exc:
        log.warning("manifest_client: could not read config.toml: %s", exc)

    return fetch_manifest(url=url, fallback=fs_path)
