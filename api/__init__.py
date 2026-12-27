"""BriefReady API package.

The first thing this package does, before any submodule reads the environment,
is load a local `.env`. That is why the loader lives here and not in main.py:
`api.gemini` reads GEMINI_MODEL while it is being imported, so the file has to
be in the environment before any of the modules below are pulled in.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path: Path | None = None) -> None:
    """Read KEY=value lines from `.env` into the environment.

    A real environment variable always wins, so a shell export or a host's
    settings still override the file. Blank lines and `#` comments are skipped,
    and one layer of surrounding quotes is stripped. Nothing is expanded: an API
    key is taken exactly as written.
    """
    if os.environ.get("BRIEFREADY_NO_DOTENV") == "1":
        return
    env_path = path if path is not None else ROOT / ".env"
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


load_env()
