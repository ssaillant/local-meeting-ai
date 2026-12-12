"""Command-line interface: `lma <command>`. Run `lma` alone for a menu."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional

from . import __version__, library, privacy
from .config import Config, ConfigError, load
from .ollama import (LLMError, LocalOnlyViolation, ManagedServer, ModelUnavailable, OllamaClient,
                     OllamaUnavailable)
from .pipeline import NotReady, Pipeline, SourceChanged
from .state import DONE, FAILED, Busy, JobStore, RunLock, run_in_progress
from .transcript import (COMPLETE, IN_PROGRESS, UNFINALIZED, InvalidTranscript, completion_state,
                         is_candidate, wait_until_stable)
from .util import MetaLog, sha256_file


def candidates(cfg: Config) -> List[Path]:
    if not cfg.transcripts.is_dir():
        return []
    return sorted((p for p in cfg.transcripts.iterdir() if is_candidate(p)),
                  key=lambda p: p.stat().st_mtime)


def resolve_transcript(cfg: Config, arg: str) -> Path:
    p = Path(arg).expanduser()
    if p.is_file():
        return p.resolve()
    if (cfg.transcripts / arg).is_file():
        return (cfg.transcripts / arg).resolve()
    hits = [c for c in candidates(cfg) if arg.lower() in c.name.lower()]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise FileNotFoundError("no transcript matches %r (looked in %s)" % (arg, cfg.transcripts))
    raise FileNotFoundError("%r matches several transcripts:\n  %s" % (arg, "\n  ".join(h.name for h in hits)))


def preflight(cfg: Config, force: bool) -> None:
    busy = privacy.capture_in_progress(cfg)
    if busy and not force:
        raise NotReady("%s. Transcription and summarization run one after the other to "
                       "limit memory pressure; try again when the call has ended (or use --force)." % busy)
    free = privacy.memory_free_percent()
    if free is not None and free < int(cfg.min_free_memory_percent) and not force:
        raise NotReady("only %d%% of memory is free (minimum %d%%). Close some applications "
                       "or use --force." % (free, int(cfg.min_free_memory_percent)))


def run_jobs(cfg: Config, paths: List[Path], model: Optional[str], force: bool) -> int:
    """Process transcripts one at a time. Returns a process exit code."""
    if not paths:
        print("Nothing to process.")
        return 0
    cfg.ensure_dirs()
    model = model or cfg.model
    log = MetaLog(cfg.logs / "lma.log")
    failures = 0
    if not force:  # answer "already processed" without starting the model server
        jobs, todo = JobStore(cfg.state), []
        for path in paths:
            if path.is_file() and jobs.is_done(sha256_file(path), model):
                print("\n▸ %s\n  already processed with %s → %s\n  (use `lma reprocess` or --force to redo)" % (
                    path.name, model, jobs.get(sha256_file(path), model)["notes_path"]))
            else:
                todo.append(path)
        paths = todo
        if not paths:
            return 0
    try:
        # Keep the Mac awake for the run: an idle sleep would stall it for hours.
        import subprocess
        subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         close_fds=True, start_new_session=True)
    except OSError:
        pass
    try:
        with RunLock(cfg.state):
            preflight(cfg, force)
            client = OllamaClient(cfg)
            with ManagedServer(cfg, client) as server:
                if server.started_by_us:
                    print("Started local Ollama server on %s%s." % (
                        client.base, " (sandboxed: no external network)" if server.sandboxed else ""))
                client.require_model(model)
                pipe = Pipeline(cfg, client, JobStore(cfg.state), log)
                for path in paths:
                    print("\n▸ %s" % path.name)
                    try:
                        res = pipe.process(path, model=model, force=force)
                    except KeyboardInterrupt:
                        print("  interrupted; finished sections are saved and will be reused on retry.")
                        failures += 1
                        break
                    except (NotReady, InvalidTranscript, LLMError, SourceChanged, FileNotFoundError) as exc:
                        print("  ✗ %s" % exc)
                        failures += 1
                        continue
                    if res.status == "skipped":
                        print("  already processed with %s → %s\n  (use `lma reprocess` or --force to redo)" % (model, res.notes_path))
                    else:
                        s = res.stats
                        print("  ✓ notes written in %ds → %s" % (s["seconds"], res.notes_path))
                        print("    %d items kept, %d excluded as unverifiable, %d citation(s) flagged" % (
                            s["items_kept"], s["items_rejected"], s["citations_invalid"]))
                        _file_in_index(cfg, client, model)
                client.unload(model)  # free memory for the next transcription
    except Busy as exc:
        print("✗ %s" % exc)
        return 3
    except NotReady as exc:
        print("✗ Not started: %s" % exc)
        return 4
    except ModelUnavailable as exc:
        print("✗ Model unavailable: %s" % exc)
        return 5
    except (OllamaUnavailable, LocalOnlyViolation) as exc:
        print("✗ %s" % exc)
        return 6
    return 1 if failures else 0


# --- commands ---------------------------------------------------------------

def memo_hint(cfg: Config) -> None:
    """Explain where a recording went when it was made as a Voice Memo."""
    d = cfg.data_path / "voice-memos"
    memos = sorted((p for p in d.iterdir() if is_candidate(p)), key=lambda p: p.stat().st_mtime) if d.is_dir() else []
    if memos:
        print("\n%d Voice Memo(s) exist in %s (newest: %s)." % (len(memos), d, memos[-1].name))
        print("Voice Memo is microphone-only and is kept apart from meetings. For calls, use")
        print("HushScribe's Call Capture. To make notes from the newest memo anyway:")
        print('  lma process "%s"' % memos[-1])
    else:
        print("Nothing has been recorded yet. In HushScribe choose Call Capture, then stop it when done.")


def cmd_latest(cfg: Config, a) -> int:
    c = candidates(cfg)
    if not c:
        print("No meeting transcripts found in %s" % cfg.transcripts)
        memo_hint(cfg)
        return 0
    path = c[-1]
    state, reason = completion_state(path, int(cfg.settle_seconds))
    if state == IN_PROGRESS:
        if not a.wait:
            print("Latest transcript is not finished: %s\n  %s\nRe-run with --wait to wait for it." % (reason, path.name))
            return 4
        print("Waiting for HushScribe to finish %s …" % path.name)
        state, reason = wait_until_stable(path, int(cfg.settle_seconds))
        if state == IN_PROGRESS:
            print("✗ %s" % reason)
            return 4
        c = candidates(cfg)  # HushScribe may have renamed the file on finalisation
        path = path if path.exists() else c[-1]
    return run_jobs(cfg, [path], a.model, a.force)


def cmd_process(cfg: Config, a) -> int:
    try:
        paths = [resolve_transcript(cfg, x) for x in a.transcript]
    except FileNotFoundError as exc:
        print("✗ %s" % exc)
        return 2
    return run_jobs(cfg, paths, a.model, a.force)


def pending(cfg: Config, model: str, include_unfinalized: bool = False):
    jobs = JobStore(cfg.state)
    todo, waiting, unfinal = [], [], []
    for p in candidates(cfg):
        state, _ = completion_state(p, int(cfg.settle_seconds))
        if state == IN_PROGRESS:
            waiting.append(p)
        elif state == UNFINALIZED and not include_unfinalized:
            if not jobs.is_done(sha256_file(p), model):
                unfinal.append(p)
        elif state in (COMPLETE, UNFINALIZED) and not jobs.is_done(sha256_file(p), model):
            todo.append(p)
    return todo, waiting, unfinal


def cmd_all(cfg: Config, a) -> int:
    model = a.model or cfg.model
    todo, waiting, unfinal = pending(cfg, model, a.include_unfinalized)
    for p in waiting:
        print("… still being written, skipped: %s" % p.name)
    for p in unfinal:
        print("… never finalised by HushScribe, skipped: %s\n  (process it explicitly with `lma process` "
              "or add --include-unfinalized; it will be flagged as possibly incomplete)" % p.name)
    print("%d transcript(s) to process with %s." % (len(todo), model))
    return run_jobs(cfg, todo, model, a.force)


def cmd_reprocess(cfg: Config, a) -> int:
    try:
        path = candidates(cfg)[-1] if a.transcript == "latest" else resolve_transcript(cfg, a.transcript)
    except (FileNotFoundError, IndexError) as exc:
        print("✗ %s" % (exc or "no transcripts found"))
        return 2
    return run_jobs(cfg, [path], a.model, True)


def cmd_rewrite(cfg: Config, a) -> int:
    """Write only the summary or only the analysis again, from the points already verified."""
    try:
        path = candidates(cfg)[-1] if a.transcript == "latest" else resolve_transcript(cfg, a.transcript)
    except (FileNotFoundError, IndexError) as exc:
        print("✗ %s" % (exc or "no transcripts found"))
        return 2
    cfg.ensure_dirs()
    try:
        subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True)
    except OSError:
        pass
    try:
        with RunLock(cfg.state):
            preflight(cfg, False)
            client = OllamaClient(cfg)
            with ManagedServer(cfg, client):
                pipe = Pipeline(cfg, client, JobStore(cfg.state), MetaLog(cfg.logs / "lma.log"))
                print("\n▸ %s\nRewriting the %s from the points already verified" % (path.name, a.part))
                t0 = time.time()
                out = pipe.rewrite(path, a.part, a.model, a.notes_model, getattr(a, "kind", None))
                print("  ✓ %s rewritten in %ds → %s" % (a.part, time.time() - t0, out))
                client.unload(pipe.last_writer)   # free memory for the next transcription
    except Busy as exc:
        print("✗ %s" % exc)
        return 3
    except (NotReady, InvalidTranscript, LLMError, SourceChanged, FileNotFoundError, ValueError,
            OllamaUnavailable, ModelUnavailable) as exc:
        print("  ✗ %s" % exc)
        return 1
    except KeyboardInterrupt:
        print("  interrupted; the existing notes are unchanged.")
        return 130
    return 0


def _file_in_index(cfg: Config, client, model: str) -> None:
    """After notes are written: file the meeting in the subject index. A failure here never
    fails the notes; `lma index` files whatever is waiting."""
    from . import syntopicon
    if not getattr(cfg, "index_subjects", True):
        return
    try:
        done, total = syntopicon.update(cfg, client, model)
        if done:
            print("    filed in the subject index (%d meeting%s indexed)" % (total, "" if total == 1 else "s"))
    except (LLMError, OllamaUnavailable, ModelUnavailable, OSError) as exc:
        print("    not filed in the subject index (%s); `lma index` will retry" % exc)


def cmd_index(cfg: Config, a) -> int:
    """File meetings in the subject index and write it."""
    from . import syntopicon
    cfg.ensure_dirs()
    waiting = [m for m in syntopicon.meetings(cfg)
               if a.rebuild or syntopicon.cache_key(m) not in syntopicon._load_cache(cfg)["filed"]]
    if not waiting:
        doc = syntopicon.refresh(cfg)
        print("Subject index is up to date: %d meeting%s, %d subject%s → %s" % (
            doc["indexed"], "" if doc["indexed"] == 1 else "s", len(doc["subjects"]),
            "" if len(doc["subjects"]) == 1 else "s", syntopicon.index_dir(cfg) / "syntopicon.md"))
        return 0
    model = a.model or cfg.model
    try:
        with RunLock(cfg.state):
            preflight(cfg, False)
            client = OllamaClient(cfg)
            with ManagedServer(cfg, client):
                client.require_model(model)
                t0 = time.time()
                done, total = syntopicon.update(cfg, client, model, rebuild=a.rebuild,
                                                progress=lambda title: print("  filing: %s" % title))
                client.unload(model)
                print("✓ %d meeting%s filed in %ds; %d in the index → %s" % (
                    done, "" if done == 1 else "s", time.time() - t0, total,
                    syntopicon.index_dir(cfg) / "syntopicon.md"))
    except Busy as exc:
        print("✗ %s" % exc)
        return 3
    except (NotReady, LLMError, OllamaUnavailable, ModelUnavailable) as exc:
        print("✗ %s" % exc)
        return 1
    return 0


def cmd_index_json(cfg: Config, a) -> int:
    """The subject index as it stands (no model is used)."""
    from . import syntopicon
    doc = syntopicon.build(cfg, syntopicon.meetings(cfg), syntopicon._load_cache(cfg))
    print(json.dumps(doc))
    return 0


def note_files(cfg: Config) -> List[Path]:
    if not cfg.notes.is_dir():
        return []
    return sorted(cfg.notes.glob("*.notes.*.md"), key=lambda p: p.stat().st_mtime, reverse=True)


def cmd_notes(cfg: Config, a) -> int:
    notes = note_files(cfg)
    if not notes:
        print("No notes yet in %s" % cfg.notes)
        return 0
    if a.which is None:
        for i, p in enumerate(notes, 1):
            print("%3d  %s  %s" % (i, time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime)), p.name))
        print("\nView one with:  lma notes <number or part of the name>   (lma notes 1 = most recent)")
        return 0
    if a.which.isdigit() and 1 <= int(a.which) <= len(notes):
        target = notes[int(a.which) - 1]
    else:
        hits = [p for p in notes if a.which.lower() in p.name.lower()]
        if len(hits) != 1:
            print("✗ %r matches %d notes files" % (a.which, len(hits)))
            return 2
        target = hits[0]
    if a.path:
        print(target)
    elif a.open:
        subprocess.call(["/usr/bin/open", "-t", str(target)])
    elif sys.stdout.isatty() and shutil.which("less"):
        subprocess.call(["less", "-R", str(target)])
    else:
        sys.stdout.write(target.read_text(encoding="utf-8"))
    return 0


def cmd_models(cfg: Config, a) -> int:
    client = OllamaClient(cfg)
    try:
        with ManagedServer(cfg, client):
            have = client.models()
            print("Ollama %s at %s" % (client.version(), client.base))
            for role, name in (("primary", cfg.model), ("benchmark", cfg.benchmark_model)):
                ok = client.has_model(name)
                print("  %-9s %-18s %s" % (role, name, "available" if ok else "NOT downloaded  →  ollama pull %s" % name))
            others = [m["name"] for m in have if m.get("name") not in (cfg.model, cfg.benchmark_model)]
            if others:
                print("  other     %s" % ", ".join(others))
            for m in have:
                print("    %-22s %5.1f GB  %s" % (m.get("name"), m.get("size", 0) / 1e9,
                                                   (m.get("details") or {}).get("quantization_level", "")))
            return 0 if client.has_model(cfg.model) else 5
    except OllamaUnavailable as exc:
        print("✗ %s" % exc)
        return 6


def cmd_verify(cfg: Config, a) -> int:
    if getattr(a, "fix_permissions", False):
        print("Tightened permissions on %d item(s)." % privacy.fix_permissions(cfg))
    rows = privacy.report(cfg)
    print("Local privacy configuration report — %s\n" % time.strftime("%Y-%m-%d %H:%M"))
    for status, title, detail in rows:
        print("[%s] %s\n       %s" % (status, title, detail))
    fails = sum(1 for r in rows if r[0] == privacy.FAIL)
    warns = sum(1 for r in rows if r[0] == privacy.WARN)
    print("\n%d failure(s), %d warning(s). This report describes configuration on this Mac; it is "
          "not a legal compliance assessment." % (fails, warns))
    return 1 if fails else 0


def cmd_status(cfg: Config, a) -> int:
    jobs = JobStore(cfg.state)
    client = OllamaClient(cfg)
    up = client.is_up()
    print("local-meeting-ai %s   config: %s" % (__version__, cfg.source))
    print("Data folder: %s" % cfg.data_path)
    print("Model: %s   context: %d tokens   section size: %d tokens" % (
        cfg.model, int(cfg.context_tokens), cfg.effective_chunk_tokens()))
    print("Ollama: %s" % ("running at %s" % client.base if up else "not running (started on demand)"))
    if up:
        try:
            loaded = [m.get("name", "?") for m in client.loaded()]
            print("Models in memory: %s" % (", ".join(loaded) or "none"))
        except Exception:
            pass
    free = privacy.memory_free_percent()
    if free is not None:
        print("Free memory: %d%%" % free)
    busy = privacy.capture_in_progress(cfg)
    if busy:
        print("Capture: %s" % busy)
    print("\nTranscripts in %s:" % cfg.transcripts)
    c = candidates(cfg)
    if not c:
        print("  (none)")
        memo_hint(cfg)
    for p in c:
        state, reason = completion_state(p, int(cfg.settle_seconds))
        print("  %s\n      file: %s (%s)" % (p.name, state, reason))
        if state == IN_PROGRESS:
            continue
        recs = jobs.for_sha(sha256_file(p))
        if not recs:
            print("      notes: not processed")
        for j in recs:
            line = "      %s: %s" % (j["model"], j["status"])
            if j["status"] == DONE:
                line += " → %s" % Path(j["notes_path"]).name
            elif j["status"] == FAILED:
                line += " after %d attempt(s): %s  (retry: lma process)" % (j.get("attempts", 1), j.get("error", ""))
            print(line)
    return 0


def cmd_watch(cfg: Config, a) -> int:
    print("Watching %s for finished transcripts (foreground; Ctrl-C to stop)." % cfg.transcripts)
    attempted = set()
    try:
        while True:
            todo, _, _ = pending(cfg, a.model or cfg.model)
            todo = [p for p in todo if sha256_file(p) not in attempted]
            if todo and not privacy.capture_in_progress(cfg):
                attempted.update(sha256_file(p) for p in todo)
                run_jobs(cfg, todo, a.model, False)
            time.sleep(max(5, a.interval))
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0


def confirm(prompt: str, word: str) -> bool:
    if not sys.stdin.isatty():
        print("(not an interactive terminal: nothing deleted)")
        return False
    ok = input("%s Type %s to confirm: " % (prompt, word)).strip().upper() == word
    if not ok:
        print("Not confirmed: nothing deleted.")
    return ok


def cmd_cleanup(cfg: Config, a) -> int:
    wavs, sess = privacy.leftover_audio(), privacy.hushscribe_session_logs()
    if privacy.capture_in_progress(cfg):
        print("HushScribe appears to be recording; not touching its temporary files.")
        return 4
    if not wavs and not sess:
        print("No leftover HushScribe temporary audio or session records found.")
        return 0
    for p in wavs:
        print("temporary audio   %8.1f MB  %s" % (p.stat().st_size / 1e6, p))
    if wavs and confirm("Delete %d temporary audio file(s)?" % len(wavs), "DELETE"):
        for p in wavs:
            p.unlink()
        print("Deleted.")
    if sess:
        print("\n%d HushScribe session record(s) (a second copy of transcript text) in\n  %s" % (len(sess), sess[0].parent))
        if confirm("Delete these %d session record(s)? Your Markdown transcripts are not affected." % len(sess), "DELETE"):
            for p in sess:
                p.unlink()
            print("Deleted.")
    return 0


def cmd_retention(cfg: Config, a) -> int:
    days = a.days or cfg.retention_days
    if not days:
        print("Retention is set to keep everything (retention_days: null). "
              "Use `lma retention --days N` to review older files.")
        return 0
    old = privacy.retention_candidates(cfg, int(days))
    if not old:
        print("Nothing older than %d days." % days)
        return 0
    for p in old:
        print("%s  %s" % (time.strftime("%Y-%m-%d", time.localtime(p.stat().st_mtime)), p))
    print("\n%d file(s) older than %d days." % (len(old), days))
    if confirm("Permanently delete them? This cannot be undone.", "DELETE"):
        for p in old:
            if p.parent == cfg.originals:
                os.chmod(p, 0o600)
            p.unlink()
        print("Deleted %d file(s)." % len(old))
    from . import syntopicon
    syntopicon.refresh(cfg)        # deleted notes leave the subject index
    return 0


# --- machine-readable commands used by the menu-bar app ----------------------

def _effective(j: dict, busy: bool) -> tuple:
    """Job status as a person would see it: a run that was killed is not
    'running', and earlier notes stay usable if a redo did not finish."""
    status, error = j["status"], j.get("error", "")
    if status == "running" and not busy:
        status, error = FAILED, "interrupted before it finished"
    if status == FAILED and j.get("notes_path") and Path(j["notes_path"]).is_file():
        return DONE, error
    return status, error


def _library(cfg: Config) -> List[dict]:
    from .pipeline import GENERIC_NAME, title_from_name
    from .transcript import HEADER_RE, parse_frontmatter
    jobs = JobStore(cfg.state)
    busy = run_in_progress(cfg.state)
    archived = set(library.archived(cfg))
    rows = []
    for kind, folder in (("meeting", cfg.transcripts), ("memo", cfg.data_path / "voice-memos")):
        if not folder.is_dir():
            continue
        for p in folder.iterdir():
            if not is_candidate(p):
                continue
            state, reason = completion_state(p, int(cfg.settle_seconds))
            if state == "not_transcript":
                continue
            meta, lines = {}, 0
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
                meta, _ = parse_frontmatter(text[:3000].splitlines())
                lines = sum(1 for l in text.splitlines() if HEADER_RE.match(l))
            except Exception:
                pass
            sha = sha256_file(p) if state != IN_PROGRESS else ""
            recs = jobs.for_sha(sha) if sha else []
            title = next((j["title"] for j in recs if j.get("title")), "") or title_from_name(p.stem)
            m = GENERIC_NAME.match(p.stem)
            when = "%s %s" % (meta.get("created", ""), meta.get("time", "")) if meta.get("created") else ""
            if not when and re.match(r"^\d{4}-\d{2}-\d{2} \d{2}-\d{2}", p.stem):
                when = p.stem[:10] + " " + p.stem[11:16].replace("-", ":")
            rows.append({
                "files": library.associated_files(cfg, p, sha, jobs),
                "path": str(p), "name": p.name, "kind": kind, "sha256": sha, "state": state,
                "archived": bool(sha) and sha in archived,
                "reason": reason, "modified": int(p.stat().st_mtime), "when": when.strip(), "lines": lines,
                "duration": str(meta.get("duration", "")) if str(meta.get("duration", "")) != "00:00" else "",
                "source_app": str(meta.get("source_app", "")),
                "title": title or ("Untitled " + {"call recording": "call", "voice memo": "voice memo", "file import": "imported file"}.get(
                    m.group(2).lower() if m else "", "transcript")),
                "titled": bool(title),
                "jobs": [{"model": j["model"], "status": _effective(j, busy)[0], "error": _effective(j, busy)[1],
                          "notes_path": j.get("notes_path", ""),
                          "structured": bool(j.get("notes_path")) and Path(j["notes_path"]).with_suffix(".json").is_file(),
                          "updated": j.get("updated", "")} for j in recs],
            })
    rows.sort(key=lambda r: r["modified"], reverse=True)
    return rows


def cmd_list_json(cfg: Config, a) -> int:
    print(json.dumps({"data_dir": str(cfg.data_path), "model": cfg.model, "meetings": _library(cfg)}))
    return 0


def cmd_show_json(cfg: Config, a) -> int:
    from .transcript import parse_file
    from . import cleanup
    try:
        path = resolve_transcript(cfg, a.transcript)
        # Shown tidied (the file itself is untouched): the same text the notes are made from.
        raw = parse_file(path)
        tr = cleanup.prepare(raw, cleanup.load_glossary(cfg.config_dir / "glossary.txt"))
    except (FileNotFoundError, InvalidTranscript) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    jobs = [j for j in JobStore(cfg.state).for_sha(sha256_file(path))
            if _effective(j, run_in_progress(cfg.state))[0] == DONE]
    jobs.sort(key=lambda j: (j["model"] != cfg.model, j.get("updated", "")))
    models_done = [j["model"] for j in jobs]     # every version that exists, default model first
    if a.model and a.model in models_done:
        jobs = [j for j in jobs if j["model"] == a.model]
    notes, notes_md = None, ""
    for j in jobs:
        side = Path(j.get("notes_path", "x")).with_suffix(".json")
        if side.is_file():
            notes = json.loads(side.read_text(encoding="utf-8"))
            break
    if notes is None and jobs and Path(jobs[0].get("notes_path", "")).is_file():
        notes_md = Path(jobs[0]["notes_path"]).read_text(encoding="utf-8")   # made before structured output existed
    names = library.speaker_names(cfg, sha256_file(path))
    suggested = library.suggest_names(tr.utterances, (notes or {}).get("people"), names)
    doc = library.apply_names({
        "path": str(path), "meta": tr.meta, "speakers": list(tr.speakers), "warnings": list(tr.warnings),
        "utterances": [{"ts": u.ts, "speaker": u.speaker, "text": u.text} for u in tr.utterances],
        "notes": notes, "notes_markdown": notes_md,
        "models_done": models_done}, names)
    doc["speaker_labels"] = [{"label": l, "name": names.get(l, ""), "suggested": suggested.get(l, "")}
                             for l in tr.speakers if l != cleanup.ASIDE]
    from . import timing
    doc["timing"] = timing.measure(raw, names)
    print(json.dumps(doc))
    return 0


def cmd_rename_json(cfg: Config, a) -> int:
    try:
        new = library.rename(cfg, resolve_transcript(cfg, a.transcript), a.title)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps({"path": str(new)}))
    return 0


def cmd_archive_json(cfg: Config, a) -> int:
    """Archive or unarchive a meeting (it stays on disk; the lists just file it away)."""
    try:
        path = resolve_transcript(cfg, a.transcript)
    except FileNotFoundError as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    on = library.set_archived(cfg, sha256_file(path), a.state == "on")
    print(json.dumps({"archived": on}))
    return 0


def cmd_forget_json(cfg: Config, a) -> int:
    removed = library.forget(cfg, a.sha256)
    from . import syntopicon
    syntopicon.refresh(cfg)        # the meeting leaves the subject index with its notes
    print(json.dumps({"removed": removed}))
    return 0


def cmd_speaker_json(cfg: Config, a) -> int:
    try:
        path = resolve_transcript(cfg, a.transcript)
    except FileNotFoundError as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps({"names": library.set_speaker_name(cfg, sha256_file(path), a.label, a.name)}))
    return 0


def cmd_info_json(cfg: Config, a) -> int:
    client = OllamaClient(cfg)
    up = client.is_up()
    models: List[str] = []
    if up:
        try:
            models = [m.get("name", "") for m in client.models()]
        except Exception:
            pass
    else:  # read the local model store without starting the server
        lib = Path.home() / ".ollama" / "models" / "manifests" / "registry.ollama.ai" / "library"
        if lib.is_dir():
            models = sorted("%s:%s" % (d.name, t.name) for d in lib.iterdir() if d.is_dir() for t in d.iterdir())
    speech = {"parakeet": "Parakeet-TDT v3", "whisperBase": "Whisper Base", "whisperLargeV3": "Whisper Large v3",
              "appleSpeech": "Apple Speech"}
    rows = privacy.report(cfg) if a.verify else []
    buffering = privacy.hushscribe_audio_buffering()
    print(json.dumps({
        "version": __version__, "data_dir": str(cfg.data_path), "notes_model": cfg.model,
        "benchmark_model": cfg.benchmark_model, "context_tokens": int(cfg.context_tokens),
        "summary_model": cfg.summary_model or cfg.model, "analysis_model": cfg.analysis_model or cfg.model,
        "temperature": float(cfg.temperature), "summary_temperature": float(cfg.summary_temperature),
        "notes_temperature": float(cfg.notes_temperature), "analysis_temperature": float(cfg.analysis_temperature),
        "max_output_tokens": int(cfg.max_output_tokens),
        "ollama_running": up, "models": models, "notes_model_available": cfg.model in models,
        "speech_model": ("Parakeet v2 (English only)" if (privacy.hush_pref("lmaEnglishOnlySpeechModel") or "0").strip() == "1"
                         and (privacy.hush_pref("transcriptionModel") or "parakeet").strip() == "parakeet"
                         else speech.get(privacy.hush_pref("transcriptionModel") or "parakeet", "unknown")),
        "hushscribe_installed": buffering is not None, "hushscribe_no_audio_build": buffering is False,
        "hushscribe_running": privacy._run(["/usr/bin/pgrep", "-x", "HushScribe"])[0] == 0,
        "auto_record": privacy.hush_pref("autoMeetingDetect") == "1",
        "capture": privacy.capture_in_progress(cfg) or "",
        "verify": [{"status": s_, "title": t, "detail": d} for s_, t, d in rows],
    }))
    return 0


SETTABLE = {"model": str, "summary_model": str, "analysis_model": str, "temperature": float,
            "summary_temperature": float, "notes_temperature": float, "analysis_temperature": float,
            "max_output_tokens": int}


def cmd_config_set(cfg: Config, a) -> int:
    """Change one setting in config.json (used by the app's Notes settings). Prints JSON."""
    from . import config as config_mod
    key, raw = a.key, a.value
    if key not in SETTABLE:
        print(json.dumps({"error": "this setting cannot be changed here: %s" % key}))
        return 2
    try:
        value = None if raw in ("", "default", "null") and key.endswith("_model") and key != "model" else SETTABLE[key](raw)
    except ValueError:
        print(json.dumps({"error": "not a valid value for %s: %s" % (key, raw)}))
        return 2
    path = cfg.config_dir / "config.json"
    cfg.ensure_dirs()
    try:
        user = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except ValueError:
        print(json.dumps({"error": "config.json is not valid JSON; fix or remove it first"}))
        return 2
    before = path.read_text(encoding="utf-8") if path.is_file() else None
    user[key] = value
    util_write = __import__("meetingai.util", fromlist=["write_json_private"]).write_json_private
    util_write(path, user)
    try:
        config_mod.load()                # the new file must still be a valid configuration
    except config_mod.ConfigError as exc:
        if before is None:
            path.unlink()
        else:
            path.write_text(before, encoding="utf-8")
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps({"ok": True, "key": key, "value": value}))
    return 0


def cmd_config(cfg: Config, a) -> int:
    print("# effective configuration (source: %s)" % cfg.source)
    print("# edit %s to change it" % (cfg.config_dir / "config.json"))
    for k in sorted(cfg.values):
        print("%-26s %r" % (k, cfg.values[k]))
    return 0


MENU = [
    ("Process latest meeting", ["latest", "--wait"]),
    ("Process a selected transcript", None),
    ("Process all unprocessed transcripts", ["all"]),
    ("View meeting notes", None),
    ("Reprocess using a different LLM", None),
    ("Check model availability", ["models"]),
    ("Verify local-only configuration", ["verify"]),
    ("Inspect current processing status", ["status"]),
]


def cmd_menu(cfg: Config, a) -> int:
    while True:
        print("\nLocal Meeting AI")
        for i, (label, _) in enumerate(MENU, 1):
            print("  %d. %s" % (i, label))
        print("  q. Quit")
        try:
            choice = input("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice in ("q", "quit", ""):
            return 0
        if not choice.isdigit() or not 1 <= int(choice) <= len(MENU):
            continue
        label, argv = MENU[int(choice) - 1]
        try:
            if argv is None and int(choice) in (2, 5):
                c = candidates(cfg)
                for i, p in enumerate(c, 1):
                    print("  %d. %s" % (i, p.name))
                sel = input("Transcript number: ").strip()
                if not sel.isdigit() or not 1 <= int(sel) <= len(c):
                    continue
                if int(choice) == 2:
                    argv = ["process", str(c[int(sel) - 1])]
                else:
                    m = input("Model [%s]: " % cfg.benchmark_model).strip() or cfg.benchmark_model
                    argv = ["reprocess", str(c[int(sel) - 1]), "--model", m]
            elif argv is None:
                main(["notes"])
                sel = input("Notes number (blank to go back): ").strip()
                if not sel:
                    continue
                argv = ["notes", sel]
        except (EOFError, KeyboardInterrupt):
            print()
            continue
        main(argv)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lma", description="Local meeting notes from HushScribe transcripts, "
                                "using only a local Ollama model. Run without a command for a menu.")
    p.add_argument("--version", action="version", version="local-meeting-ai " + __version__)
    p.add_argument("--context", type=int, metavar="TOKENS", help="override context window (e.g. 8192, 32768)")
    sub = p.add_subparsers(dest="cmd")

    def common(sp):
        sp.add_argument("--model", help="Ollama model to use (default: configured primary model)")
        sp.add_argument("--force", action="store_true", help="redo even if already processed; skip readiness checks")

    sp = sub.add_parser("latest", help="process the most recent meeting transcript")
    common(sp)
    sp.add_argument("--wait", action="store_true", help="wait for HushScribe to finish writing it")
    sp.set_defaults(fn=cmd_latest)
    sp = sub.add_parser("process", help="process selected transcript(s)")
    sp.add_argument("transcript", nargs="+", help="path, file name, or unique part of the name")
    common(sp)
    sp.set_defaults(fn=cmd_process)
    sp = sub.add_parser("all", help="process every unprocessed transcript (also retries failed ones)")
    common(sp)
    sp.add_argument("--include-unfinalized", action="store_true")
    sp.set_defaults(fn=cmd_all)
    sp = sub.add_parser("reprocess", help="process again with a different LLM")
    sp.add_argument("transcript", help="path, name fragment, or 'latest'")
    sp.add_argument("--model", required=True)
    sp.set_defaults(fn=cmd_reprocess)
    sp = sub.add_parser("rewrite", help="write the summary or the analysis again (fast; keeps the verified points)")
    sp.add_argument("transcript", help="path, name fragment, or 'latest'")
    sp.add_argument("--part", required=True, choices=["summary", "notes", "analysis"])
    sp.add_argument("--kind", choices=["interview", "meeting"], help="for --part notes: which template (default: decided from the content)")
    sp.add_argument("--model", help="model to write with (default: the configured writer)")
    sp.add_argument("--notes-model", help="which set of notes to rewrite (default: the main model's)")
    sp.set_defaults(fn=cmd_rewrite)
    sp = sub.add_parser("index", help="file meetings under subjects and write the index across meetings")
    sp.add_argument("--rebuild", action="store_true", help="file every meeting again from scratch")
    sp.add_argument("--model", help="model that chooses the headings (default: the notes model)")
    sp.set_defaults(fn=cmd_index)
    sub.add_parser("index-json", help=argparse.SUPPRESS).set_defaults(fn=cmd_index_json)
    sp = sub.add_parser("archive-json", help=argparse.SUPPRESS)
    sp.add_argument("transcript")
    sp.add_argument("state", choices=["on", "off"])
    sp.set_defaults(fn=cmd_archive_json)
    sp = sub.add_parser("config-set", help=argparse.SUPPRESS)
    sp.add_argument("key")
    sp.add_argument("value")
    sp.set_defaults(fn=cmd_config_set)
    sp = sub.add_parser("notes", help="list or view meeting notes")
    sp.add_argument("which", nargs="?")
    sp.add_argument("--open", action="store_true", help="open in the default text editor")
    sp.add_argument("--path", action="store_true", help="print only the file path")
    sp.set_defaults(fn=cmd_notes)
    sub.add_parser("models", help="check model availability").set_defaults(fn=cmd_models)
    for name in ("verify", "privacy"):
        sp = sub.add_parser(name, help="verify local-only configuration (privacy report)")
        sp.add_argument("--fix-permissions", action="store_true")
        sp.set_defaults(fn=cmd_verify)
    sub.add_parser("status", help="inspect current processing status").set_defaults(fn=cmd_status)
    sp = sub.add_parser("watch", help="foreground loop: process transcripts as they are completed")
    sp.add_argument("--model")
    sp.add_argument("--interval", type=int, default=15)
    sp.set_defaults(fn=cmd_watch)
    sub.add_parser("cleanup-temp", help="review leftover HushScribe temp audio / session records").set_defaults(fn=cmd_cleanup)
    sp = sub.add_parser("retention", help="review files older than the retention period (asks before deleting)")
    sp.add_argument("--days", type=int)
    sp.set_defaults(fn=cmd_retention)
    sub.add_parser("config", help="show the effective configuration").set_defaults(fn=cmd_config)
    sp = sub.add_parser("list-json", help=argparse.SUPPRESS)
    sp.set_defaults(fn=cmd_list_json)
    sp = sub.add_parser("show-json", help=argparse.SUPPRESS)
    sp.add_argument("transcript")
    sp.add_argument("--model")
    sp.set_defaults(fn=cmd_show_json)
    sp = sub.add_parser("rename-json", help=argparse.SUPPRESS)
    sp.add_argument("transcript")
    sp.add_argument("title")
    sp.set_defaults(fn=cmd_rename_json)
    sp = sub.add_parser("forget-json", help=argparse.SUPPRESS)
    sp.add_argument("sha256")
    sp.set_defaults(fn=cmd_forget_json)
    sp = sub.add_parser("speaker-json", help=argparse.SUPPRESS)
    sp.add_argument("transcript")
    sp.add_argument("label")
    sp.add_argument("name")
    sp.set_defaults(fn=cmd_speaker_json)
    sp = sub.add_parser("info-json", help=argparse.SUPPRESS)
    sp.add_argument("--verify", action="store_true")
    sp.set_defaults(fn=cmd_info_json)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    os.umask(0o077)
    args = build_parser().parse_args(argv)
    try:
        cfg = load({"context_tokens": args.context})
    except ConfigError as exc:
        print("✗ Configuration error: %s" % exc)
        return 2
    cfg.ensure_dirs()
    fn = getattr(args, "fn", None) or cmd_menu
    return int(fn(cfg, args) or 0)
