"""Configuration: defaults, user overrides, and derived paths.

User config lives at <data_dir>/config/config.json (outside the code repo).
Environment overrides (used by tests): LMA_DATA_DIR, LMA_CONFIG.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

DEFAULTS: Dict[str, Any] = {
    "data_dir": "~/LocalMeetingAI",
    # Ollama endpoint. Only loopback addresses are accepted (enforced in code).
    "ollama_host": "127.0.0.1",
    "ollama_port": 11434,
    "model": "qwen3.5:9b",
    "benchmark_model": "ministral-3:8b",
    # Optional: a different installed model to WRITE the summary or the analysis from the
    # points the main model verified. null = the main model writes both.
    "summary_model": None,
    "analysis_model": None,
    # Context window sent to Ollama as num_ctx. 8192 / 16384 / 32768 are sensible.
    "context_tokens": 16384,
    "chunk_tokens": 2200,
    "chunk_overlap_tokens": 350,
    "max_output_tokens": 5000,
    # How freely the model words things: 0 = most literal and repeatable, 1 = most varied.
    # "temperature" is used when the model reads the transcript and checks claims.
    "temperature": 0.2,
    "summary_temperature": 0.1,
    "notes_temperature": 0.1,
    "analysis_temperature": 0.3,
    "think": False,
    "keep_alive": "5m",
    "request_timeout_seconds": 1800,
    "llm_retries": 2,
    # Second-pass LLM check of decisions / action items / deadlines.
    "llm_verify": True,
    # A transcript must be unchanged for this long before it counts as complete.
    "settle_seconds": 20,
    # Start `ollama serve` ourselves when it is not running, stop it afterwards.
    "manage_server": True,
    # Run the server we start under a macOS sandbox profile that denies all
    # non-loopback network traffic (kernel-enforced local-only).
    "sandbox_server": True,
    # Refuse to load the LLM when free memory is below this percentage.
    "min_free_memory_percent": 15,
    # Retention: null = keep forever. Nothing is ever deleted without confirmation.
    "retention_days": None,
    # Give each meeting a descriptive title and rename HushScribe's generically
    # named transcript ("... Call Recording.md") to match. Content is never changed.
    "rename_transcripts": True,
    # After notes are written, file the meeting in the index of subjects across meetings.
    "index_subjects": True,
}

LOOPBACK_NAMES = {"localhost", "127.0.0.1", "::1"}


class ConfigError(Exception):
    pass


class Config:
    def __init__(self, values: Dict[str, Any], source: str):
        self.values = values
        self.source = source
        for k, v in values.items():
            setattr(self, k, v)
        self.data_path = Path(os.path.expanduser(str(values["data_dir"]))).resolve()
        self.transcripts = self.data_path / "transcripts"
        self.notes = self.data_path / "notes"
        self.originals = self.data_path / "originals"
        self.state = self.data_path / "state"
        self.work = self.state / "work"
        self.logs = self.data_path / "logs"
        self.config_dir = self.data_path / "config"

    @property
    def base_url(self) -> str:
        host = self.values["ollama_host"]
        if ":" in host:  # IPv6 literal
            host = "[%s]" % host
        return "http://%s:%d" % (host, int(self.values["ollama_port"]))

    def dirs(self):
        return [self.data_path, self.transcripts, self.notes, self.originals,
                self.state, self.work, self.logs, self.config_dir]

    def ensure_dirs(self) -> None:
        for d in self.dirs():
            d.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(d, 0o700)
            except OSError:
                pass

    def effective_chunk_tokens(self) -> int:
        """Chunk size that is guaranteed to fit the context window."""
        ctx = int(self.values["context_tokens"])
        out = int(self.values["max_output_tokens"])
        room = int((ctx - 1200 - out) * 0.9)
        return max(400, min(int(self.values["chunk_tokens"]), room))

    def effective_output_tokens(self) -> int:
        ctx = int(self.values["context_tokens"])
        return max(512, min(int(self.values["max_output_tokens"]), ctx // 3))


def validate(values: Dict[str, Any]) -> None:
    host = str(values["ollama_host"]).strip().lower()
    if host not in LOOPBACK_NAMES:
        raise ConfigError(
            "ollama_host must be a loopback address (127.0.0.1, localhost or ::1); "
            "got %r. Remote inference is not permitted." % values["ollama_host"])
    if int(values["context_tokens"]) < 2048:
        raise ConfigError("context_tokens must be at least 2048")
    for k in ("temperature", "summary_temperature", "notes_temperature", "analysis_temperature"):
        if not isinstance(values[k], (int, float)) or isinstance(values[k], bool) or not 0 <= values[k] <= 1.5:
            raise ConfigError("%s must be a number between 0 and 1.5" % k)
    if not 500 <= int(values["max_output_tokens"]) <= 12000:
        raise ConfigError("max_output_tokens must be between 500 and 12000")
    rd = values.get("retention_days")
    if rd is not None and (not isinstance(rd, int) or rd < 1):
        raise ConfigError("retention_days must be null or a positive integer")


def load(overrides: Dict[str, Any] = None) -> Config:
    values = dict(DEFAULTS)
    if os.environ.get("LMA_DATA_DIR"):
        values["data_dir"] = os.environ["LMA_DATA_DIR"]
    cfg_path = os.environ.get("LMA_CONFIG")
    if not cfg_path:
        cfg_path = os.path.join(os.path.expanduser(str(values["data_dir"])), "config", "config.json")
    source = "defaults"
    if os.path.isfile(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as fh:
                user = json.load(fh)
        except (OSError, ValueError) as exc:
            raise ConfigError("Cannot read config %s: %s" % (cfg_path, exc))
        unknown = sorted(set(user) - set(DEFAULTS))
        if unknown:
            raise ConfigError("Unknown config keys in %s: %s" % (cfg_path, ", ".join(unknown)))
        values.update(user)
        source = cfg_path
        if os.environ.get("LMA_DATA_DIR"):
            values["data_dir"] = os.environ["LMA_DATA_DIR"]
    if overrides:
        values.update({k: v for k, v in overrides.items() if v is not None})
    validate(values)
    return Config(values, source)
