"""Parse, validate and assess HushScribe Markdown transcripts.

Format (verified against HushScribe v3.5.0, Storage/TranscriptLogger.swift):

    ---
    type: meeting
    created: "2026-03-23"
    time: "10:00"
    duration: "18:42"          <- "00:00" until the session is finalised
    source_app: "Zoom"
    attendees: ["You", "Speaker 2"]
    ---
    # Call Recording — 2026-03-23 10:00
    ## Transcript
    **You** (10:00:03)
    text...

Utterances are appended live; diarization and frontmatter are rewritten after
the call ends. `duration` changing from "00:00" is the completion signal.
"""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Two header styles exist: "**You** (10:00:03)" in files HushScribe writes while
# recording, and "**You** `10:00:03`" in its Transcript Viewer's Markdown export.
# The patched recorder adds, hidden in a comment, the exact start of the speech (seconds from the
# start of the capture) and its length: "**You** (10:00:03) <!--t 1.84 2.31-->".
HEADER_RE = re.compile(r"^\*\*(?P<speaker>[^*\n]+)\*\* (?:\((?P<ts>\d{2}:\d{2}:\d{2})\)|`(?P<ts2>\d{2}:\d{2}:\d{2})`)"
                       r"(?:\s*<!--t (?P<start>\d+(?:\.\d+)?) (?P<dur>\d+(?:\.\d+)?)-->)?\s*$")
FM_KV_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$")
TERMINAL_PUNCT = (".", "?", "!", "…", '"', "”", ")", "]")


class InvalidTranscript(Exception):
    pass


@dataclass
class Utterance:
    idx: int
    speaker: str
    ts: str          # clock time HH:MM:SS exactly as written in the transcript
    seconds: int     # monotonic seconds (handles a call crossing midnight)
    text: str
    start: Optional[float] = None   # exact start of the speech, seconds from the start of the capture
    dur: Optional[float] = None     # exact length of the speech in seconds

    def line(self) -> str:
        return "[%s] %s: %s" % (self.ts, self.speaker, self.text)


@dataclass
class Transcript:
    path: Optional[Path]
    meta: Dict[str, object]
    title: str
    context: str
    utterances: List[Utterance]
    warnings: List[str] = field(default_factory=list)

    @property
    def speakers(self) -> List[str]:
        seen: List[str] = []
        for u in self.utterances:
            if u.speaker not in seen:
                seen.append(u.speaker)
        return seen

    @property
    def finalized(self) -> bool:
        return str(self.meta.get("duration", "")) not in ("", "00:00")

    def by_ts(self) -> Dict[str, List[Utterance]]:
        out: Dict[str, List[Utterance]] = {}
        for u in self.utterances:
            out.setdefault(u.ts, []).append(u)
        return out


def _unquote(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1].replace('\\"', '"')
    return v


def parse_frontmatter(lines: List[str]) -> Tuple[Dict[str, object], int]:
    """Minimal YAML subset reader. Returns (meta, index of first body line)."""
    if not lines or lines[0].strip() != "---":
        return {}, 0
    meta: Dict[str, object] = {}
    key = None
    for i in range(1, len(lines)):
        raw = lines[i]
        if raw.strip() == "---":
            return meta, i + 1
        m = FM_KV_RE.match(raw)
        if m:
            key, val = m.group(1), m.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                inner = val[1:-1].strip()
                meta[key] = [_unquote(x) for x in re.findall(r'"(?:[^"\\]|\\.)*"|[^,\s][^,]*', inner)] if inner else []
            elif val == "":
                meta[key] = []
            else:
                meta[key] = _unquote(val)
        elif raw.strip().startswith("- ") and key is not None and isinstance(meta.get(key), list):
            meta[key].append(_unquote(raw.strip()[2:]))
    raise InvalidTranscript("frontmatter is not terminated")


def _to_seconds(ts: str) -> int:
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)


def parse_text(text: str, path: Optional[Path] = None) -> Transcript:
    lines = text.splitlines()
    meta, start = parse_frontmatter(lines)
    if str(meta.get("type", "")) == "summary":
        raise InvalidTranscript("file is a HushScribe summary, not a transcript")
    title, context = "", ""
    t_idx = None
    for i in range(start, len(lines)):
        if lines[i].startswith("# ") and not title:
            title = lines[i][2:].strip()
        if lines[i].strip() == "## Transcript":
            t_idx = i
            break
    if t_idx is None:
        # Tolerate files without the heading if utterance headers exist.
        if not any(HEADER_RE.match(l) for l in lines):
            raise InvalidTranscript("no '## Transcript' section and no utterance headers found")
        t_idx = start - 1
    else:
        ctx_lines, in_ctx = [], False
        for l in lines[start:t_idx]:
            if l.strip() == "## Context":
                in_ctx = True
                continue
            if in_ctx and l.strip() != "---":
                ctx_lines.append(l)
        context = "\n".join(ctx_lines).strip()

    utterances: List[Utterance] = []
    cur: Optional[dict] = None
    stray: List[str] = []
    day_offset, prev_raw = 0, None
    for l in lines[t_idx + 1:]:
        m = HEADER_RE.match(l)
        if m:
            if cur is not None:
                utterances.append(cur)  # type: ignore[arg-type]
            ts = m.group("ts") or m.group("ts2")
            raw = _to_seconds(ts)
            if prev_raw is not None and raw < prev_raw - 12 * 3600:
                day_offset += 86400  # crossed midnight
            prev_raw = raw
            cur = {"speaker": m.group("speaker").strip(), "ts": ts,
                   "seconds": raw + day_offset, "lines": [],
                   "start": float(m.group("start")) if m.group("start") else None,
                   "dur": float(m.group("dur")) if m.group("dur") else None}
        elif cur is not None:
            cur["lines"].append(l)
        elif l.strip() and not l.startswith("#") and l.strip() != "---":
            stray.append(l)
    if cur is not None:
        utterances.append(cur)  # type: ignore[arg-type]

    out: List[Utterance] = []
    empty = 0
    for u in utterances:
        body = " ".join(x.strip() for x in u["lines"] if x.strip())  # type: ignore[index]
        if not body:
            empty += 1
            continue
        out.append(Utterance(len(out), u["speaker"], u["ts"], u["seconds"], body,  # type: ignore[index]
                             u["start"], u["dur"]))  # type: ignore[index]
    if not out:
        raise InvalidTranscript("transcript contains no utterances")

    tr = Transcript(path, meta, title, context, out)
    tr.warnings = integrity_warnings(tr, empty, len(stray))
    return tr


def parse_file(path: Path) -> Transcript:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise InvalidTranscript("file is not valid UTF-8 text")
    return parse_text(text, Path(path))


def _fmt_dur(seconds: int) -> str:
    return "%d:%02d" % (seconds // 60, seconds % 60)


def integrity_warnings(tr: Transcript, empty: int = 0, stray: int = 0) -> List[str]:
    """Heuristic signs that a transcript is incomplete or degraded."""
    w: List[str] = []
    us = tr.utterances
    if not tr.meta:
        w.append("No HushScribe frontmatter (this looks like a Transcript Viewer export or an edited "
                 "file): meeting date, duration and finalisation status are unknown.")
    elif not tr.finalized:
        w.append("Transcript was never finalised by HushScribe (duration is 00:00): the "
                 "recording may have been interrupted and the end may be missing.")
    last = us[-1].text.rstrip()
    if last and not last.endswith(TERMINAL_PUNCT):
        w.append("Final utterance at %s ends without terminal punctuation: the transcript "
                 "may be cut off mid-sentence." % us[-1].ts)
    for a, b in zip(us, us[1:]):
        gap = b.seconds - a.seconds
        if gap >= 300:
            w.append("Gap of %s with no transcribed speech between %s and %s: capture may "
                     "have paused or failed." % (_fmt_dur(gap), a.ts, b.ts))
        elif gap < 0:
            w.append("Timestamps go backwards between %s and %s." % (a.ts, b.ts))
    speakers = tr.speakers
    if "Them" in speakers:
        w.append("Speaker label 'Them' is present: speaker separation did not run for some "
                 "or all remote audio, so several people may share that label.")
    if tr.meta.get("type") == "meeting":
        if "You" not in speakers:
            w.append("No utterances from 'You': microphone capture may have failed.")
        if speakers == ["You"]:
            w.append("Only 'You' was transcribed: system-audio capture of remote "
                     "participants may have failed.")
    dur = str(tr.meta.get("duration", ""))
    m = re.match(r"^(\d+):(\d{2})$", dur)
    if m and tr.finalized:
        declared = int(m.group(1)) * 60 + int(m.group(2))
        span = us[-1].seconds - us[0].seconds
        if declared - span > max(600, declared // 4):
            w.append("Declared duration %s is much longer than the transcribed span %s: "
                     "part of the meeting may be missing." % (dur, _fmt_dur(span)))
    if empty:
        w.append("%d utterance header(s) had no text." % empty)
    if stray:
        w.append("%d line(s) of text appear before the first speaker header." % stray)
    return w


# --- completion detection -------------------------------------------------

COMPLETE, IN_PROGRESS, UNFINALIZED, NOT_TRANSCRIPT = "complete", "in_progress", "unfinalized", "not_transcript"
STALE_SECONDS = 600
_DURATION_RE = re.compile(r'^duration:\s*"?(\d{2,}:\d{2})"?\s*$', re.M)
_TYPE_RE = re.compile(r'^type:\s*"?([A-Za-z]+)"?\s*$', re.M)


def is_candidate(path: Path) -> bool:
    name = path.name
    return (path.is_file() and name.endswith(".md") and not name.startswith(".")
            and not name.endswith(" summary.md"))


def completion_state(path: Path, settle_seconds: int = 20, now: Optional[float] = None) -> Tuple[str, str]:
    """Classify a file: complete / in_progress / unfinalized / not_transcript."""
    now = time.time() if now is None else now
    try:
        st = path.stat()
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            head = fh.read(4096)
    except OSError as exc:
        return NOT_TRANSCRIPT, "unreadable (%s)" % type(exc).__name__
    tm = _TYPE_RE.search(head)
    if tm and tm.group(1) == "summary":
        return NOT_TRANSCRIPT, "HushScribe summary file"
    age = now - st.st_mtime
    # HushScribe rewrites via hidden temp files in the same directory.
    for tmp in path.parent.glob(".hushscribe_*tmp.md"):
        try:
            if now - tmp.stat().st_mtime < STALE_SECONDS:
                return IN_PROGRESS, "HushScribe is rewriting a transcript in this folder"
        except OSError:
            pass
    if age < settle_seconds:
        return IN_PROGRESS, "modified %ds ago (settle time %ds)" % (int(age), settle_seconds)
    dm = _DURATION_RE.search(head)
    if dm is None:
        return COMPLETE, "no HushScribe duration field; file is stable"
    if dm.group(1) == "00:00":
        # The recorder app sets LMA_RECORDER_IDLE=1 when it knows nothing is being
        # recorded, so an abandoned file is not mistaken for a live recording.
        if age < STALE_SECONDS and os.environ.get("LMA_RECORDER_IDLE") != "1":
            return IN_PROGRESS, "recording or speaker identification still running"
        return UNFINALIZED, "never finalised by HushScribe (possibly interrupted)"
    return COMPLETE, "finalised by HushScribe"


def wait_until_stable(path: Path, settle_seconds: int, timeout: int = 900, poll: float = 2.0) -> Tuple[str, str]:
    """Block until the file is complete/unfinalized or the timeout expires."""
    deadline = time.time() + timeout
    last = None
    while True:
        state, reason = completion_state(path, settle_seconds)
        if state != IN_PROGRESS:
            # Confirm size and mtime really are stable across one poll.
            sig = (path.stat().st_size, path.stat().st_mtime)
            if sig == last:
                return state, reason
            last = sig
        if time.time() >= deadline:
            return IN_PROGRESS, "timed out waiting for the transcript to finish"
        time.sleep(poll)
