"""Local privacy configuration report and related housekeeping checks.

Everything here inspects this machine only. Nothing is deleted or changed
by the report itself.
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import time
from pathlib import Path
from typing import List, Optional, Tuple

from .config import Config
from .ollama import OllamaClient
from .transcript import IN_PROGRESS, completion_state, is_candidate

PASS, WARN, FAIL, INFO = "PASS", "WARN", "FAIL", "INFO"
SYNC_MARKERS = ("/Library/Mobile Documents", "/Library/CloudStorage", "/Dropbox", "/OneDrive",
                "/Google Drive", "/GoogleDrive", "/iCloud Drive", "/Box Sync", "/pCloud", "/Sync/")
HUSH_DOMAIN = "com.drcursor.hushscribe"
REPO = Path(__file__).resolve().parent.parent


def _run(cmd: List[str], timeout: int = 10) -> Tuple[int, str]:
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                           universal_newlines=True)
        return p.returncode, p.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 127, ""


def user_temp_dir() -> Path:
    rc, out = _run(["/usr/bin/getconf", "DARWIN_USER_TEMP_DIR"])
    return Path(out) if rc == 0 and out else Path(os.environ.get("TMPDIR", "/tmp"))


def leftover_audio() -> List[Path]:
    """Temp audio HushScribe would normally delete (left after a crash/force-quit)."""
    found: List[Path] = []
    for d in {user_temp_dir(), Path("/tmp"), Path("/private/tmp")}:
        try:
            found += [p for p in d.glob("hushscribe_*.wav") if p.is_file()]
        except OSError:
            pass
    return sorted(set(p.resolve() for p in found))


def hushscribe_session_logs() -> List[Path]:
    d = Path.home() / "Library/Application Support/HushScribe/sessions"
    return sorted(d.glob("*.jsonl")) if d.is_dir() else []


def hushscribe_audio_buffering(app: Path = Path("/Applications/HushScribe.app")) -> Optional[bool]:
    """True if the installed HushScribe contains the code that buffers system
    audio to a temp WAV, False if it is the patched no-audio build, None if
    HushScribe is not installed."""
    binary = app / "Contents" / "MacOS" / "HushScribe"
    try:
        data = binary.read_bytes()
    except OSError:
        return None
    return b"hushscribe_sys_audio_" in data


def hush_pref(key: str) -> Optional[str]:
    rc, out = _run(["/usr/bin/defaults", "read", HUSH_DOMAIN, key])
    return out if rc == 0 else None


def capture_in_progress(cfg: Config) -> Optional[str]:
    """Best-effort detection that HushScribe is recording or finishing a call."""
    now = time.time()
    for p in leftover_audio():
        try:
            if now - p.stat().st_mtime < 90:
                return "HushScribe is currently capturing audio"
        except OSError:
            pass
    if cfg.transcripts.is_dir():
        for p in cfg.transcripts.iterdir():
            if is_candidate(p):
                st = p.stat()
                if now - st.st_mtime < 180 and completion_state(p, 0)[0] == IN_PROGRESS:
                    return "a transcript is still being written"
    return None


def memory_free_percent() -> Optional[int]:
    rc, out = _run(["/usr/bin/memory_pressure"], timeout=15)
    m = re.search(r"free percentage:\s*(\d+)%", out)
    return int(m.group(1)) if m else None


def ollama_listeners() -> List[str]:
    rc, out = _run(["/usr/sbin/lsof", "-nP", "-iTCP", "-sTCP:LISTEN"])
    addrs = []
    for line in out.splitlines():
        if line.lower().startswith("ollama"):
            m = re.search(r"TCP\s+(\S+)\s+\(LISTEN\)", line)
            if m:
                addrs.append(m.group(1))
    return sorted(set(addrs))


def ollama_server_env() -> Optional[str]:
    rc, out = _run(["/usr/bin/pgrep", "-f", r"^([^ ]*/)?ollama serve"])
    if rc != 0 or not out:
        return None
    rc, env = _run(["/bin/ps", "eww", "-o", "command=", "-p", out.split()[0]])
    return env if rc == 0 else ""


def bad_permissions(cfg: Config, include_files: bool = False) -> List[Path]:
    """Items under the data folder that other users could read.

    Folders are the control that matters: with every folder owner-only, files
    inside are unreachable whatever their own mode (HushScribe creates its
    transcripts with default permissions).
    """
    bad = []
    if not cfg.data_path.exists():
        return bad
    for root, dirs, files in os.walk(str(cfg.data_path)):
        for n in [""] + (files if include_files else []):
            p = Path(root) / n if n else Path(root)
            try:
                if stat.S_IMODE(p.lstat().st_mode) & 0o077:
                    bad.append(p)
            except OSError:
                pass
    return bad


def fix_permissions(cfg: Config) -> int:
    n = 0
    for p in bad_permissions(cfg, include_files=True):
        os.chmod(p, stat.S_IMODE(p.lstat().st_mode) & 0o700)
        n += 1
    return n


def retention_candidates(cfg: Config, days: int) -> List[Path]:
    cutoff = time.time() - days * 86400
    out = []
    for d in (cfg.transcripts, cfg.notes, cfg.originals, cfg.work):
        if d.is_dir():
            out += [p for p in d.rglob("*") if p.is_file() and not p.name.startswith(".")
                    and p.stat().st_mtime < cutoff]
    return sorted(out)


def report(cfg: Config) -> List[Tuple[str, str, str]]:
    R: List[Tuple[str, str, str]] = []
    add = lambda s, t, d: R.append((s, t, d))  # noqa: E731

    add(PASS, "Summarizer endpoint", "%s (loopback only; non-loopback hosts are rejected in code)" % cfg.base_url)

    client = OllamaClient(cfg)
    up = client.is_up()
    listeners = ollama_listeners()
    if not up and not listeners:
        add(INFO, "Ollama server", "not running. `lma` starts it on demand bound to 127.0.0.1 with "
            "OLLAMA_NO_CLOUD=1%s, and stops it afterwards." % (
                " inside a no-external-network sandbox" if cfg.sandbox_server else ""))
    else:
        exposed = [a for a in listeners if not a.startswith(("127.0.0.1:", "[::1]:", "localhost:"))]
        if exposed:
            add(FAIL, "Ollama network binding", "listening on %s — reachable from other machines. "
                "Quit Ollama and unset OLLAMA_HOST." % ", ".join(exposed))
        else:
            add(PASS, "Ollama network binding", "listening only on %s" % (", ".join(listeners) or "loopback"))
        env = ollama_server_env()
        if env is None:
            add(WARN, "Ollama cloud features", "server process not identifiable; cannot confirm OLLAMA_NO_CLOUD")
        elif "OLLAMA_NO_CLOUD=1" in env or "OLLAMA_NO_CLOUD=true" in env:
            add(PASS, "Ollama cloud features", "disabled for the running server (OLLAMA_NO_CLOUD=1)")
        else:
            add(WARN, "Ollama cloud features", "the running server was not started by `lma` and does not "
                "show OLLAMA_NO_CLOUD=1. Quit the Ollama app and let `lma` start the server itself.")
        if "OLLAMA_DEBUG=1" in (env or "") or "OLLAMA_DEBUG=2" in (env or ""):
            add(FAIL, "Ollama debug logging", "OLLAMA_DEBUG is on: prompts may be written to Ollama's log")
    rc, lhost = _run(["/bin/launchctl", "getenv", "OLLAMA_HOST"])
    if lhost and not lhost.startswith(("127.", "localhost", "[::1]")):
        add(FAIL, "OLLAMA_HOST (login session)", "set to %s; the Ollama app would expose the API" % lhost)
    sj = Path.home() / ".ollama" / "server.json"
    if sj.exists():
        try:
            if json.loads(sj.read_text()).get("disable_ollama_cloud") is True:
                add(PASS, "Ollama app cloud setting", "disable_ollama_cloud is true in ~/.ollama/server.json")
        except ValueError:
            pass
    if up:
        try:
            models = client.models()
            remote = [m.get("name", "?") for m in models
                      if m.get("remote_host") or m.get("remote_model") or "cloud" in str(m.get("name", ""))]
            if remote:
                add(FAIL, "Cloud models", "installed model(s) run remotely: %s. Remove with `ollama rm`." % ", ".join(remote))
            else:
                add(PASS, "Installed models", "%d, all stored locally: %s" % (
                    len(models), ", ".join(m.get("name", "?") for m in models) or "none"))
        except Exception:
            add(WARN, "Installed models", "could not list models")
    log = Path.home() / ".ollama" / "logs"
    if log.is_dir():
        add(INFO, "Ollama app logs", "%s exists (written by the Ollama desktop app, not by `lma`, which "
            "discards server output). Prompts are logged there only in debug mode." % log)

    dp = str(cfg.data_path)
    synced = [m for m in SYNC_MARKERS if m.lower() in (dp + "/").lower()]
    home = str(Path.home())
    icloud = False
    for sub, key in (("Desktop", "FXICloudDriveDesktop"), ("Documents", "FXICloudDriveDocuments")):
        if dp.startswith(os.path.join(home, sub)) and _run(["/usr/bin/defaults", "read", "com.apple.finder", key])[1] == "1":
            icloud = True
    if synced or icloud:
        add(FAIL, "Data folder location", "%s is inside a cloud-synchronised folder" % dp)
    else:
        add(PASS, "Data folder location", "%s is not in a known cloud-synchronised folder" % dp)

    bad = bad_permissions(cfg)
    if bad:
        add(WARN, "Filesystem permissions", "%d folder(s) accessible to other users. Fix: lma verify --fix-permissions" % len(bad))
    elif cfg.data_path.exists():
        loose = len(bad_permissions(cfg, include_files=True))
        add(PASS, "Filesystem permissions", "every data folder is owner-only (0700), so no other user can reach the files"
            + ("; %d file(s) inside carry default modes (tighten with: lma verify --fix-permissions)" % loose if loose else ""))

    rc, fv = _run(["/usr/bin/fdesetup", "status"])
    add(PASS if "FileVault is On" in fv else FAIL, "FileVault disk encryption", fv.splitlines()[0] if fv else "unknown")
    rc, sw = _run(["/usr/sbin/sysctl", "-n", "vm.swapusage"])
    add(PASS if "encrypted" in sw else WARN, "Swap", "meeting text can reach swap under memory pressure; swap is %s" % (
        "encrypted" if "encrypted" in sw else "NOT reported as encrypted"))
    rc, tm = _run(["/usr/bin/tmutil", "isexcluded", dp])
    rc2, dest = _run(["/usr/bin/tmutil", "destinationinfo"])
    add(INFO, "Time Machine", "%s; %s" % (
        "data folder excluded" if "[Excluded]" in tm else "data folder NOT excluded",
        "no backup destination configured" if "No destinations" in dest else "a backup destination is configured"))
    add(INFO, "Spotlight", "indexing of the data folder is %s" % (
        "disabled (.metadata_never_index)" if (cfg.data_path / ".metadata_never_index").exists()
        else "enabled (local index only)"))

    vault = hush_pref("vaultMeetingsPath")
    if vault is None:
        add(WARN, "HushScribe transcript folder", "not configured yet; set it to %s in HushScribe → Settings" % cfg.transcripts)
    elif Path(vault).expanduser().resolve() == cfg.transcripts:
        add(PASS, "HushScribe transcript folder", vault)
    else:
        add(WARN, "HushScribe transcript folder", "%s (expected %s)" % (vault, cfg.transcripts))
    add(PASS if hush_pref("autoMeetingDetect") in (None, "0") else WARN, "HushScribe auto-record",
        "off" if hush_pref("autoMeetingDetect") in (None, "0") else "ON — calls are recorded automatically")
    state = hushscribe_audio_buffering()
    if state is False:
        add(PASS, "HushScribe build", "patched no-audio build: the code that wrote call audio to a temporary file is absent from the installed app")
    elif state is True:
        add(WARN, "HushScribe build", "the installed HushScribe is a stock build that writes call audio to a temporary file "
            "(it may have been updated or reinstalled). Rebuild: scripts/build_hushscribe_noaudio.sh --install")
    wavs = leftover_audio()
    if wavs:
        size = sum(p.stat().st_size for p in wavs) / 1e6
        add(WARN, "Leftover temporary audio", "%d file(s), %.1f MB, from HushScribe (normally deleted when a "
            "call ends). Review and remove: lma cleanup-temp" % (len(wavs), size))
    else:
        add(PASS, "Leftover temporary audio", "none found")
    if Path("/tmp/hushscribe.log").exists():
        add(WARN, "HushScribe debug log", "/tmp/hushscribe.log exists (written only by debug builds)")
    sess = hushscribe_session_logs()
    add(INFO, "HushScribe session records", "%d file(s) in ~/Library/Application Support/HushScribe/sessions "
        "hold a second copy of transcript text%s" % (len(sess), "; review with: lma cleanup-temp" if sess else ""))

    if (REPO / ".git").exists():
        rc, remotes = _run(["/usr/bin/git", "-C", str(REPO), "remote"])
        add(WARN if remotes else PASS, "Code repository", "git remote(s) configured: %s" % remotes.replace("\n", ", ")
            if remotes else "no git remote configured; code is not published anywhere")
    try:
        inside = cfg.data_path == REPO or REPO in cfg.data_path.parents
    except Exception:
        inside = False
    add(FAIL if inside else PASS, "Data kept out of the code repository",
        "data folder is inside the code folder" if inside else "data folder is separate from %s" % REPO)
    add(INFO, "Application log", "%s records job hashes, counts and timings only — no meeting content or file names" % (cfg.logs / "lma.log"))
    add(INFO, "Retention", "keep forever (nothing is deleted automatically)" if cfg.retention_days is None
        else "review items older than %d days with: lma retention" % cfg.retention_days)
    return R
