"""Loopback-only Ollama client and optional managed server.

No third-party HTTP library is used. Proxies are bypassed explicitly so a
system proxy can never forward a request off this machine.
"""
from __future__ import annotations

import ipaddress
import json
import os
import shutil
import signal
import subprocess
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from .config import Config


class LocalOnlyViolation(Exception):
    pass


class OllamaUnavailable(Exception):
    pass


class ModelUnavailable(Exception):
    pass


class LLMError(Exception):
    pass


class Truncated(LLMError):
    """The model stopped at its output-token limit; `content` is partial."""

    def __init__(self, content: str):
        super().__init__("model output was cut off at the output-token limit")
        self.content = content


# Kernel-enforced: the Ollama server may only talk to this machine.
SANDBOX_PROFILE = """(version 1)
(allow default)
(deny network-outbound)
(allow network-outbound (remote ip "localhost:*"))
(allow network-outbound (remote unix-socket))
(deny network-inbound)
(allow network-inbound (local ip "localhost:*"))
"""


def assert_loopback(host: str) -> None:
    h = host.strip().lower().strip("[]")
    if h == "localhost":
        return
    try:
        if ipaddress.ip_address(h).is_loopback:
            return
    except ValueError:
        pass
    raise LocalOnlyViolation("refusing to contact non-loopback host %r" % host)


def server_env(cfg: Config) -> Dict[str, str]:
    """Environment for an `ollama serve` that we start ourselves."""
    env = dict(os.environ)
    for k in list(env):
        if k.upper().startswith(("OLLAMA_", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")):
            del env[k]
    env.update({
        "OLLAMA_HOST": "%s:%d" % (cfg.ollama_host, int(cfg.ollama_port)),
        "OLLAMA_NO_CLOUD": "1",
        "OLLAMA_ORIGINS": "http://127.0.0.1",
        "OLLAMA_DEBUG": "0",
        "OLLAMA_MAX_LOADED_MODELS": "1",
        "OLLAMA_NUM_PARALLEL": "1",
        "OLLAMA_MAX_QUEUE": "4",
        "OLLAMA_CONTEXT_LENGTH": str(int(cfg.context_tokens)),
        "OLLAMA_KEEP_ALIVE": str(cfg.keep_alive),
        "OLLAMA_NOPRUNE": "1",
    })
    return env


class OllamaClient:
    def __init__(self, cfg: Config):
        assert_loopback(str(cfg.ollama_host))
        self.cfg = cfg
        self.base = cfg.base_url
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _request(self, path: str, payload: Optional[dict] = None, timeout: float = 10) -> dict:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(self.base + path, data=data,
                                     headers={"Content-Type": "application/json"},
                                     method="POST" if data is not None else "GET")
        try:
            with self._opener.open(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = json.loads(exc.read().decode("utf-8")).get("error", "")
            except Exception:
                pass
            if exc.code == 404 and "model" in body.lower():
                raise ModelUnavailable(body or "model not found")
            raise LLMError("Ollama HTTP %d: %s" % (exc.code, body[:200]))
        except (urllib.error.URLError, ConnectionError, OSError) as exc:
            raise OllamaUnavailable("cannot reach Ollama at %s (%s)" % (self.base, type(exc).__name__))
        except ValueError:
            raise LLMError("Ollama returned a non-JSON response")

    def is_up(self) -> bool:
        try:
            self._request("/api/version", timeout=2)
            return True
        except (OllamaUnavailable, LLMError):
            return False

    def version(self) -> str:
        return str(self._request("/api/version", timeout=5).get("version", "?"))

    def models(self) -> List[dict]:
        return list(self._request("/api/tags", timeout=10).get("models", []))

    def has_model(self, name: str) -> bool:
        want = name if ":" in name else name + ":latest"
        return any(m.get("name") == want or m.get("model") == want for m in self.models())

    def require_model(self, name: str) -> None:
        if not self.has_model(name):
            raise ModelUnavailable(
                "model %r is not downloaded. Run:  ollama pull %s" % (name, name))

    def loaded(self) -> List[dict]:
        return list(self._request("/api/ps", timeout=5).get("models", []))

    def chat(self, model: str, system: str, user: str, schema: Optional[dict] = None,
             max_tokens: Optional[int] = None, temperature: Optional[float] = None) -> str:
        cfg = self.cfg
        payload: Dict[str, Any] = {
            "model": model,
            "stream": False,
            "keep_alive": cfg.keep_alive,
            "think": bool(cfg.think),
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "options": {
                "num_ctx": int(cfg.context_tokens),
                "temperature": float(cfg.temperature if temperature is None else temperature),
                # Qwen3.5 ships with presence_penalty 1.5, which discourages the
                # verbatim repetition that faithful quoting requires.
                "presence_penalty": 0.0,
                "num_predict": int(max_tokens or cfg.effective_output_tokens()),
            },
        }
        if schema is not None:
            payload["format"] = schema
        try:
            resp = self._request("/api/chat", payload, timeout=float(cfg.request_timeout_seconds))
        except LLMError as exc:
            if "think" in str(exc).lower():  # model without a thinking switch
                payload.pop("think", None)
                resp = self._request("/api/chat", payload, timeout=float(cfg.request_timeout_seconds))
            else:
                raise
        content = (resp.get("message") or {}).get("content", "")
        if not content.strip():
            raise LLMError("model returned an empty response (done_reason=%s)" % resp.get("done_reason"))
        if resp.get("done_reason") == "length":
            raise Truncated(content)
        return content

    def unload(self, model: str) -> None:
        try:
            self._request("/api/generate", {"model": model, "keep_alive": 0}, timeout=30)
        except Exception:
            pass


class ManagedServer:
    """Start `ollama serve` only if nothing is listening; stop it on exit."""

    def __init__(self, cfg: Config, client: OllamaClient):
        self.cfg = cfg
        self.client = client
        self.proc: Optional[subprocess.Popen] = None
        self.started_by_us = False
        self.sandboxed = False

    def __enter__(self) -> "ManagedServer":
        if self.client.is_up():
            return self
        if not self.cfg.manage_server:
            raise OllamaUnavailable("Ollama is not running at %s and manage_server is off. "
                                    "Start it with:  ollama serve" % self.client.base)
        binary = shutil.which("ollama") or "/usr/local/bin/ollama"
        if not os.path.exists(binary):
            raise OllamaUnavailable("the `ollama` command was not found; install Ollama first")
        cmd = [binary, "serve"]
        if self.cfg.sandbox_server and os.path.exists("/usr/bin/sandbox-exec"):
            cmd = ["/usr/bin/sandbox-exec", "-p", SANDBOX_PROFILE] + cmd
            self.sandboxed = True
        # Server output is discarded: it must never become a log of meeting content.
        self.proc = subprocess.Popen(cmd, env=server_env(self.cfg), stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     start_new_session=True)
        self.started_by_us = True
        deadline = time.time() + 30
        while time.time() < deadline:
            if self.client.is_up():
                return self
            if self.proc.poll() is not None:
                break
            time.sleep(0.3)
        self.__exit__(None, None, None)
        raise OllamaUnavailable("started `ollama serve` but it did not become ready")

    def __exit__(self, *exc: Any) -> None:
        if self.proc is not None and self.proc.poll() is None:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
                self.proc.wait(timeout=15)
            except Exception:
                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                except Exception:
                    pass
        self.proc = None
