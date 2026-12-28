"""Bounded LRU verdict cache for /api/check.

Keys every result by SHA-256 of:
    project_type + checklist_hash + model + temperature + normalised_text

A repeat run of the same brief with the same model and temperature returns the
identical verdicts with zero model calls. In-memory by default (keeping the
zero-server-storage guarantee on the public host); set BRIEFREADY_CACHE_DIR to
persist entries to local JSON files across restarts during evaluations.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from collections import OrderedDict
from pathlib import Path
from typing import Any

MAX_CACHE_ENTRIES = int(os.environ.get("BRIEFREADY_CACHE_MAX", "512"))
_WS_RE = re.compile(r"\s+")

_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()


def normalise_key_text(text: str) -> str:
    return _WS_RE.sub(" ", (text or "").strip())


def checklist_hash(checklist: dict) -> str:
    raw = json.dumps(checklist.get("items", []), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def make_key(
    *,
    project_type: str,
    text: str,
    model: str,
    temperature: float,
    chash: str = "",
) -> str:
    payload = "\n".join([
        project_type.strip().lower(),
        chash,
        model.strip().lower(),
        f"{float(temperature):.4f}",
        normalise_key_text(text),
    ])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _disk_path(key: str) -> Path | None:
    raw_dir = os.environ.get("BRIEFREADY_CACHE_DIR", "").strip()
    if not raw_dir:
        return None
    directory = Path(raw_dir)
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{key}.json"


def get(key: str) -> dict[str, Any] | None:
    if key in _cache:
        _cache.move_to_end(key)
        return copy.deepcopy(_cache[key])
    path = _disk_path(key)
    if path is not None and path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        _cache[key] = data
        _cache.move_to_end(key)
        _evict()
        return copy.deepcopy(data)
    return None


def set(key: str, value: dict[str, Any]) -> None:
    snapshot = copy.deepcopy(value)
    _cache[key] = snapshot
    _cache.move_to_end(key)
    _evict()
    path = _disk_path(key)
    if path is not None:
        try:
            path.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


def _evict() -> None:
    while len(_cache) > MAX_CACHE_ENTRIES:
        _cache.popitem(last=False)


def clear() -> None:
    _cache.clear()


def stats() -> dict[str, int]:
    return {"entries": len(_cache), "max_entries": MAX_CACHE_ENTRIES}
