"""Library housekeeping used by the app: rename a meeting, forget a deleted one,
and give speaker labels display names.

None of this edits what was said. Renaming changes file names and the title
recorded in generated notes; speaker names are kept in a separate file and
applied only when a meeting is displayed.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Dict, List

from .config import Config
from .pipeline import clean_title
from .state import JobStore
from .util import sha256_file, slug, write_json_private, write_private

DATE_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2}[ _T]\d{2}[-.:]\d{2}(?:[-.:]\d{2})?)\s+")


def associated_files(cfg: Config, path: Path, sha: str, jobs: JobStore) -> List[str]:
    """Everything on disk that belongs to one meeting (for deletion)."""
    files = [path]
    if sha:
        for j in jobs.for_sha(sha):
            if j.get("notes_path"):
                n = Path(j["notes_path"])
                files += [n, n.with_suffix(".json")]
        files += sorted(cfg.originals.glob(sha[:12] + "__*"))
    seen, out = set(), []
    for f in files:
        if f.is_file() and str(f) not in seen:
            seen.add(str(f))
            out.append(str(f))
    return out


def forget(cfg: Config, sha: str) -> int:
    """Drop the job records, saved analyses and speaker names for a meeting
    whose files have been deleted. Returns the number of records removed."""
    jobs = JobStore(cfg.state)
    keys = [k for k, j in jobs.jobs.items() if j.get("sha256") == sha]
    for k in keys:
        del jobs.jobs[k]
    if keys:
        write_json_private(jobs.path, jobs.jobs)
    work = cfg.work / sha[:16]
    if sha and work.is_dir():
        shutil.rmtree(str(work), ignore_errors=True)
    if sha in archived(cfg):
        set_archived(cfg, sha, False)
    names = _load_names(cfg)
    if names.pop(sha, None) is not None:
        write_json_private(_names_path(cfg), names)
    return len(keys)


def rename(cfg: Config, path: Path, new_title: str, by_user: bool = True) -> Path:
    """Give a meeting a new title: renames the transcript and its notes files
    (keeping the date prefix) and updates the title inside generated notes."""
    title = clean_title(new_title)
    if len(title) < 1:
        raise ValueError("the title is empty")
    path = Path(path)
    m = DATE_PREFIX.match(path.stem)
    stem = ("%s %s" % (m.group(1), title)) if m else title
    target = path.with_name(stem + path.suffix)
    if target != path:
        if target.exists():
            raise ValueError("another recording already has that name")
        path.rename(target)
    sha = sha256_file(target)
    jobs = JobStore(cfg.state)
    for j in jobs.for_sha(sha):
        fields: Dict[str, object] = {"title": title, "source_path": str(target)}
        if by_user:
            fields["title_user"] = True     # a title the user typed is never replaced automatically
        old = Path(j.get("notes_path") or "")
        if j.get("notes_path") and old.is_file():
            new = cfg.notes / ("%s.notes.%s.md" % (stem, slug(j["model"])))
            if new != old:
                old.rename(new)
                if old.with_suffix(".json").is_file():
                    old.with_suffix(".json").rename(new.with_suffix(".json"))
            fields["notes_path"] = str(new)
            _retitle_notes(new, title, target.name)
        jobs.update(sha, j["model"], **fields)
    return target


def _retitle_notes(md: Path, title: str, source_name: str) -> None:
    safe = title.replace('"', "'")
    text = md.read_text(encoding="utf-8")
    text = re.sub(r'(?m)^title: ".*"$', lambda _: 'title: "%s"' % safe, text, count=1)
    text = re.sub(r'(?m)^source_transcript: ".*"$', lambda _: 'source_transcript: "%s"' % source_name.replace('"', "'"), text, count=1)
    text = re.sub(r"(?m)^# Meeting notes — .*$", lambda _: "# Meeting notes — %s" % title, text, count=1)
    write_private(md, text)
    side = md.with_suffix(".json")
    if side.is_file():
        data = json.loads(side.read_text(encoding="utf-8"))
        data["title"], data["source_transcript"] = title, source_name
        write_json_private(side, data)


# --- archive ---------------------------------------------------------------

def _archive_path(cfg: Config) -> Path:
    return cfg.state / "archived.json"


def archived(cfg: Config) -> List[str]:
    """Content hashes of meetings the user has archived (kept, but out of the main lists)."""
    p = _archive_path(cfg)
    try:
        data = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else []
    except ValueError:
        data = []
    return [x for x in data if isinstance(x, str)]


def set_archived(cfg: Config, sha: str, on: bool) -> bool:
    cur = [x for x in archived(cfg) if x != sha]
    if on and sha:
        cur.append(sha)
    write_json_private(_archive_path(cfg), cur)
    return on


# --- speaker display names -------------------------------------------------

def _names_path(cfg: Config) -> Path:
    return cfg.state / "speaker-names.json"


def _load_names(cfg: Config) -> Dict[str, Dict[str, str]]:
    p = _names_path(cfg)
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            return {}
    return {}


def speaker_names(cfg: Config, sha: str) -> Dict[str, str]:
    return dict(_load_names(cfg).get(sha, {}))


def set_speaker_name(cfg: Config, sha: str, label: str, name: str) -> Dict[str, str]:
    """Name a speaker label for one meeting ('' removes the name). The transcript
    keeps its original labels; the name is applied when the meeting is shown."""
    name = re.sub(r"\s+", " ", re.sub(r"[\[\]*`\x00-\x1f]", " ", name)).strip()[:60]
    names = _load_names(cfg)
    mine = names.get(sha, {})
    if name and name != label:
        mine[label] = name
    else:
        mine.pop(label, None)
    if mine:
        names[sha] = mine
    else:
        names.pop(sha, None)
    write_json_private(_names_path(cfg), names)
    return mine


def suggest_names(utterances, people, names: Dict[str, str]) -> Dict[str, str]:
    """Names to offer for numbered voice labels ("Speaker 2"), from introductions in the words.

    A label gets a suggestion only when every introduction that falls on its lines gives the same
    name and no other label was introduced under that name. Nothing is applied: the user confirms
    each one. "Them" is never offered a name, because it can cover several people."""
    found: Dict[str, set] = {}
    by_ts: Dict[str, List[str]] = {}
    for u in utterances:
        by_ts.setdefault(u.ts, []).append(u.speaker)
    for p in people or []:
        name = (p.get("name") or "").strip()
        labels = by_ts.get(p.get("ts") or "", [])
        # Several lines can share a time (a chair's hand-over and the reply): the name is the last one's.
        if name and labels and re.fullmatch(r"Speaker \d+", labels[-1]):
            found.setdefault(labels[-1], set()).add(name)
    out = {l: next(iter(n)) for l, n in found.items() if len(n) == 1 and not names.get(l)}
    taken = {v.lower() for v in names.values()}
    counts: Dict[str, int] = {}
    for v in out.values():
        counts[v.lower()] = counts.get(v.lower(), 0) + 1
    return {l: v for l, v in out.items() if counts[v.lower()] == 1 and v.lower() not in taken}


def apply_names(doc: dict, names: Dict[str, str]) -> dict:
    """Return the show-json document with speaker labels replaced by their names."""
    if not names:
        return doc
    # Longest labels first so "Speaker 12" is not caught by "Speaker 1".
    pattern = re.compile(r"(?<![\w])(%s)(?![\w])" % "|".join(
        re.escape(l) for l in sorted(names, key=len, reverse=True)))

    def text(s):
        return pattern.sub(lambda m: names[m.group(1)], s) if isinstance(s, str) else s

    def label(s):
        return names.get(s, s)

    doc["speakers"] = [label(s) for s in doc.get("speakers", [])]
    for u in doc.get("utterances", []):
        u["speaker"] = label(u["speaker"])
    doc["warnings"] = [text(w) for w in doc.get("warnings", [])]
    n = doc.get("notes")
    if n:
        n["speakers"] = [label(s) for s in n.get("speakers", [])]
        n["integrity_warnings"] = [text(w) for w in n.get("integrity_warnings", [])]
        n["summary_md"], n["discussion_md"] = text(n.get("summary_md", "")), text(n.get("discussion_md", ""))
        if n.get("notes_md"):
            n["notes_md"] = text(n["notes_md"])
        for p in n.get("people", []):
            p["name"] = text(p.get("name", ""))
        for t in n.get("topics", []):
            t["summary"] = text(t.get("summary", ""))
        for it in n.get("items", []) + n.get("rejected", []):
            for k in ("speaker", "owner"):
                if it.get(k):
                    it[k] = label(it[k]) if it[k] in names else text(it[k])
            for k in ("statement", "reasoning", "reason"):
                if it.get(k):
                    it[k] = text(it[k])
            if it.get("flags"):
                it["flags"] = [text(f) for f in it["flags"]]
    return doc
