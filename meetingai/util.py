"""Small helpers: hashing, private file writes, content-free logging."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def write_private(path: Path, text: str) -> None:
    """Atomic write with owner-only permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".lma_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, 0o600)
        os.replace(tmp, str(path))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_json_private(path: Path, obj: Any) -> None:
    write_private(path, json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True))


def est_tokens(text: str) -> int:
    """Conservative token estimate (over-counts for English prose)."""
    return int(math.ceil(len(text) / 3.2))


def slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9.]+", "-", text).strip("-").lower()


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


class MetaLog:
    """Append-only operational log. Records metadata only.

    Never pass transcript text, model output, or file names here: file names
    can carry meeting titles. Jobs are identified by a hash prefix.
    """

    SAFE_VALUE = re.compile(r"^[A-Za-z0-9_.:+\-/%]{0,80}$")

    def __init__(self, path: Path):
        self.path = path

    def event(self, name: str, **fields: Any) -> None:
        parts = [now_iso(), name]
        for k in sorted(fields):
            v = str(fields[k])
            if not self.SAFE_VALUE.match(v):
                v = "<redacted>"
            parts.append("%s=%s" % (k, v))
        line = " ".join(parts) + "\n"
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(str(self.path), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as fh:
                fh.write(line)
        except OSError:
            pass
