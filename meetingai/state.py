"""Job registry: prevents duplicate processing and supports retries.

Jobs are keyed by (sha256 of transcript content, model). A HushScribe rename
therefore does not cause reprocessing, and an edited transcript is a new job.
"""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
from typing import Dict, Optional

from .util import now_iso, write_json_private

DONE, FAILED, RUNNING = "done", "failed", "running"


class Busy(Exception):
    pass


class RunLock:
    """One summarization run at a time (keeps LLM memory use sequential)."""

    def __init__(self, state_dir: Path):
        self.path = state_dir / "run.lock"
        self.fh = None

    def __enter__(self) -> "RunLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = open(self.path, "a+")
        try:
            fcntl.flock(self.fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.fh.close()
            raise Busy("another `lma` run is already processing; wait for it to finish")
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        return self

    def __exit__(self, *exc) -> None:
        if self.fh:
            fcntl.flock(self.fh, fcntl.LOCK_UN)
            self.fh.close()


class JobStore:
    def __init__(self, state_dir: Path):
        self.path = state_dir / "jobs.json"
        self.jobs: Dict[str, dict] = {}
        if self.path.exists():
            try:
                self.jobs = json.loads(self.path.read_text(encoding="utf-8"))
            except ValueError:
                # Keep the damaged file for inspection; start a fresh registry.
                self.path.replace(self.path.with_suffix(".corrupt.json"))
                self.jobs = {}

    @staticmethod
    def key(sha: str, model: str) -> str:
        return "%s|%s" % (sha, model)

    def get(self, sha: str, model: str) -> Optional[dict]:
        return self.jobs.get(self.key(sha, model))

    def for_sha(self, sha: str):
        return [j for j in self.jobs.values() if j["sha256"] == sha]

    def is_done(self, sha: str, model: str) -> bool:
        j = self.get(sha, model)
        return bool(j and j["status"] == DONE and Path(j.get("notes_path", "")).exists())

    def update(self, sha: str, model: str, **fields) -> dict:
        k = self.key(sha, model)
        j = self.jobs.get(k) or {"sha256": sha, "model": model, "attempts": 0, "created": now_iso()}
        j.update(fields)
        j["updated"] = now_iso()
        self.jobs[k] = j
        write_json_private(self.path, self.jobs)
        return j

    def start(self, sha: str, model: str, source: Path) -> dict:
        j = self.get(sha, model) or {}
        return self.update(sha, model, status=RUNNING, source_path=str(source),
                           attempts=int(j.get("attempts", 0)) + 1, error="")


def run_in_progress(state_dir: Path) -> bool:
    """True while some `lma` process holds the run lock."""
    path = state_dir / "run.lock"
    if not path.exists():
        return False
    try:
        with open(path, "a+") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fh, fcntl.LOCK_UN)
        return False
    except OSError:
        return True
