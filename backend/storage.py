"""Filesystem helper allowing bundled data reads locally and /tmp writes on Vercel."""

from __future__ import annotations

import tempfile
from pathlib import Path

BUNDLE_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TMP_DATA_DIR = Path(tempfile.gettempdir()) / "ecopulse_data"


def resolve_read_path(filename: str) -> Path:
    """Return /tmp override if present, otherwise the bundled data file path."""
    tmp_path = TMP_DATA_DIR / filename
    if tmp_path.exists():
        return tmp_path
    return BUNDLE_DATA_DIR / filename


def read_text_if_exists(filename: str, encoding: str = "utf-8") -> str | None:
    path = resolve_read_path(filename)
    if not path.exists():
        return None
    return path.read_text(encoding=encoding)


def write_text_safe(filename: str, content: str, encoding: str = "utf-8") -> Path:
    """Write under data/ when writable, falling back to /tmp on read-only serverless FS."""
    target = BUNDLE_DATA_DIR / filename
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding=encoding)
        return target
    except OSError:
        tmp_target = TMP_DATA_DIR / filename
        tmp_target.parent.mkdir(parents=True, exist_ok=True)
        tmp_target.write_text(content, encoding=encoding)
        return tmp_target


def remove_file_safe(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError:
        pass
