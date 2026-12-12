"""An index of subjects across meetings (a "syntopicon"): for each subject, what every meeting
said about it, with references back to the transcripts.

How it is made:
- The local model does one small job per meeting: it files that meeting's topics under short
  subject headings, reusing headings already in the index where they fit. It is shown the topic
  titles, their summaries and a few of the verified points, never the transcript.
- Everything listed under a heading is copied from the meeting's verified notes (topics and the
  points that passed verification), with its time reference. Nothing is written by the model
  here except the headings themselves.
- The result is two files in <data>/index: "syntopicon.md" to read or search, and
  "syntopicon.json" for the app. Both are rebuilt from the notes each time, so a meeting whose
  notes are deleted disappears from the index.

The files hold meeting content, so they live in the data folder with the same private
permissions as the notes, never in the project folder.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .config import Config
from .util import now_iso, write_json_private, write_private

OTHER = "Other"
MAX_WORDS = 4
MAX_HEADINGS = 2            # per topic
# The kinds of verified point listed under a subject, with the label shown for each.
KINDS = [("decision", "Decided"), ("action_item", "Action"), ("deadline", "Deadline"),
         ("open_question", "Open"), ("proposal_not_adopted", "Not adopted"),
         ("key_point", "Point"), ("argument", "Argument"), ("objection", "Objection"),
         ("qualification", "Qualification"), ("minority_position", "Minority view")]
LABEL = dict(KINDS)
ORDER = {k: i for i, (k, _) in enumerate(KINDS)}

SCHEMA = {
    "type": "object",
    "properties": {"topics": {"type": "array", "items": {
        "type": "object",
        "properties": {"n": {"type": "integer"},
                       "headings": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": MAX_HEADINGS}},
        "required": ["n", "headings"]}}},
    "required": ["topics"],
}

SYSTEM = """You file the topics of one meeting under subject headings. The headings build an index of \
subjects across many meetings, like the subject index at the back of a book.

Rules:
- A heading is a noun phrase of 1 to 3 words naming the general matter discussed ("Ferry timetable", \
"Risk thresholds", "Budget"). It is not a sentence, not the name of the meeting, not a person, \
and not a detail of this one meeting.
- Give every topic ONE heading. Give a second only when the topic is plainly about two separate \
matters. Never more than two.
- REUSE a heading from EXISTING HEADINGS, copied exactly, whenever the topic belongs under it, \
even if the fit is loose: a broad shared heading is better than a precise new one. Make a new \
heading only when no existing heading could reasonably hold the topic, and then make it broad \
enough that another meeting on the same matter would use it too.
- Use only what the topic text says. Write headings in the language of the topics.
- Answer for every topic number given."""

USER = """EXISTING HEADINGS:
{headings}

TOPICS OF THIS MEETING:
{topics}

File each topic."""


def index_dir(cfg: Config) -> Path:
    return cfg.data_path / "index"


def _cache_path(cfg: Config) -> Path:
    return cfg.state / "syntopicon.json"


def _load_cache(cfg: Config) -> dict:
    try:
        c = json.loads(_cache_path(cfg).read_text(encoding="utf-8"))
        if isinstance(c, dict) and isinstance(c.get("filed"), dict):
            return c
    except (OSError, ValueError):
        pass
    return {"filed": {}}


def _key(heading: str) -> str:
    """What makes two headings the same one: case, punctuation and a plural "s" are ignored."""
    words = re.sub(r"[^\w\s&/+-]", " ", heading, flags=re.UNICODE).casefold().split()
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")) else w
                    for w in words)


def _secs(ts: str) -> int:
    try:
        h, m, s = (int(x) for x in ts.split(":"))
        return h * 3600 + m * 60 + s
    except (ValueError, AttributeError):
        return -1


def meetings(cfg: Config) -> List[dict]:
    """One structured notes file per meeting: the default model's if there is one, else the newest."""
    best: Dict[str, dict] = {}
    if not cfg.notes.is_dir():
        return []
    for p in cfg.notes.glob("*.notes.*.json"):
        try:
            n = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        sha = n.get("source_sha256")
        if not sha or not isinstance(n.get("topics"), list) or not n["topics"]:
            continue
        n["_file"] = p
        cur = best.get(sha)
        rank = (n.get("model") == cfg.model, str(n.get("generated", "")))
        if cur is None or rank > (cur.get("model") == cfg.model, str(cur.get("generated", ""))):
            best[sha] = n
    out = list(best.values())
    out.sort(key=lambda n: (str((n.get("meta") or {}).get("created", "")), str((n.get("meta") or {}).get("time", ""))))
    return out


def cache_key(notes: dict) -> str:
    return "%s:%s:%s" % (notes.get("source_sha256"), notes.get("model"), notes.get("generated"))


def points_by_topic(notes: dict) -> List[List[dict]]:
    """The verified points of a meeting, each under the topic during which it was said."""
    topics = notes.get("topics") or []
    starts = [_secs(t.get("start", "")) for t in topics]
    out: List[List[dict]] = [[] for _ in topics]
    for it in notes.get("items") or []:
        if it.get("type") not in LABEL or not it.get("statement"):
            continue
        at = _secs(it.get("ts", ""))
        where = 0
        for i, s in enumerate(starts):
            if s >= 0 and at >= s:
                where = i
        out[where].append(it)
    for pts in out:
        pts.sort(key=lambda it: (ORDER[it["type"]], _secs(it.get("ts", ""))))
    return out


def clean_headings(raw, known: Dict[str, str], banned: set) -> List[str]:
    """Headings the model gave for one topic, tidied: short, not a speaker label, and spelled like
    the heading already in the index when it is the same one."""
    out: List[str] = []
    for h in raw if isinstance(raw, list) else []:
        if not isinstance(h, str):
            continue
        h = re.sub(r"\s+", " ", h).strip(" .;:,\"'“”‘’-–—")
        k = _key(h)
        if not k or len(k.split()) > MAX_WORDS or k in banned:
            continue
        name = known.get(k) or (h[0].upper() + h[1:])
        if k not in {_key(o) for o in out}:
            out.append(name)
    return out[:MAX_HEADINGS]


def file_meeting(cfg: Config, client, model: str, notes: dict, known: Dict[str, str]) -> List[List[str]]:
    """Ask the local model for the subject headings of each topic of one meeting."""
    topics = notes["topics"]
    pts = points_by_topic(notes)
    lines = []
    for i, t in enumerate(topics):
        extra = "; ".join(p["statement"] for p in pts[i][:3])
        lines.append("%d. %s — %s%s" % (i + 1, t.get("title", ""), t.get("summary", ""),
                                        (" Points: " + extra) if extra else ""))
    existing = "\n".join("- " + h for h in sorted(known.values(), key=str.casefold)) or "(none yet)"
    raw = client.chat(model, SYSTEM, USER.format(headings=existing, topics="\n".join(lines)),
                      schema=SCHEMA, max_tokens=min(4096, 200 + 60 * len(topics)), temperature=0.0)
    try:
        answer = json.loads(raw)
    except ValueError:
        answer = {}
    banned = {_key(s) for s in notes.get("speakers") or []} | {_key(notes.get("title", ""))}
    filed: List[List[str]] = [[] for _ in topics]
    for row in answer.get("topics", []) if isinstance(answer, dict) else []:
        n = row.get("n") if isinstance(row, dict) else None
        if isinstance(n, int) and 1 <= n <= len(topics):
            filed[n - 1] = clean_headings(row.get("headings"), known, banned)
            for h in filed[n - 1]:
                known.setdefault(_key(h), h)
    return [f or [OTHER] for f in filed]


def update(cfg: Config, client, model: Optional[str] = None, rebuild: bool = False,
           only_sha: Optional[str] = None, progress=None) -> Tuple[int, int]:
    """File every meeting not yet in the index (or all of them again), then write the index.
    Returns (meetings filed now, meetings in the index)."""
    model = model or cfg.model
    ms = meetings(cfg)
    if rebuild:
        # Twice over: the first round finds which headings several meetings share; the second
        # files every meeting again with only those on offer, so one-off headings that a shared
        # one could hold are folded into it.
        first: Dict[str, List[List[str]]] = {}
        known: Dict[str, str] = {}
        for m in ms:
            if progress:
                progress(m.get("title") or m.get("source_transcript") or "")
            first[cache_key(m)] = file_meeting(cfg, client, model, m, known)
        used: Dict[str, set] = {}
        for k, filed in first.items():
            for hs in filed:
                for h in hs:
                    used.setdefault(_key(h), set()).add(k)
        known = {k: v for k, v in known.items() if len(used.get(k, ())) >= 2}
        cache = {"filed": {}}
        for m in ms:
            if progress:
                progress(m.get("title") or m.get("source_transcript") or "")
            cache["filed"][cache_key(m)] = file_meeting(cfg, client, model, m, known)
            write_json_private(_cache_path(cfg), cache)
        return len(ms), refresh(cfg, cache)["indexed"]
    cache = _load_cache(cfg)
    known = {}
    for m in ms:
        for hs in cache["filed"].get(cache_key(m), []):
            for h in hs:
                known.setdefault(_key(h), h)
    done = 0
    for m in ms:
        k = cache_key(m)
        if k in cache["filed"] and len(cache["filed"][k]) == len(m["topics"]):
            continue
        if only_sha and m.get("source_sha256") != only_sha:
            continue
        if progress:
            progress(m.get("title") or m.get("source_transcript") or "")
        cache["filed"][k] = file_meeting(cfg, client, model, m, known)
        done += 1
        write_json_private(_cache_path(cfg), cache)      # keep what is done if a later one fails
    return done, refresh(cfg, cache)["indexed"]


def refresh(cfg: Config, cache: Optional[dict] = None) -> dict:
    """Write the index files again from the notes that exist now. Uses no model."""
    cache = cache or _load_cache(cfg)
    ms = meetings(cfg)
    live = {cache_key(m) for m in ms}
    if set(cache["filed"]) - live:                       # notes deleted or replaced since
        cache["filed"] = {k: v for k, v in cache["filed"].items() if k in live}
        write_json_private(_cache_path(cfg), cache)
    doc = build(cfg, ms, cache)
    if not doc["indexed"] and not index_dir(cfg).is_dir():
        return doc
    index_dir(cfg).mkdir(parents=True, exist_ok=True)
    try:
        index_dir(cfg).chmod(0o700)
    except OSError:
        pass
    write_json_private(index_dir(cfg) / "syntopicon.json", doc)
    write_private(index_dir(cfg) / "syntopicon.md", markdown(doc))
    return doc


def build(cfg: Config, ms: List[dict], cache: dict) -> dict:
    from . import library
    subjects: Dict[str, dict] = {}
    together: Dict[str, Dict[str, int]] = {}
    indexed = pending = 0
    for m in ms:
        filed = cache["filed"].get(cache_key(m))
        if not filed or len(filed) != len(m["topics"]):
            pending += 1
            continue
        indexed += 1
        sha = m["source_sha256"]
        names = library.speaker_names(cfg, sha)
        meta = m.get("meta") or {}
        pts = points_by_topic(m)
        for i, t in enumerate(m["topics"]):
            topic = {"title": t.get("title", ""), "ts": t.get("start", ""), "summary": t.get("summary", ""),
                     "points": [{k: v for k, v in (
                         ("kind", LABEL[p["type"]]), ("text", p["statement"]), ("ts", p.get("ts", "")),
                         ("speaker", p.get("who") or names.get(p.get("speaker", ""), p.get("speaker", ""))),
                         ("owner", p.get("owner", "")), ("due", p.get("due", ""))) if v} for p in pts[i]]}
            for h in filed[i]:
                s = subjects.setdefault(_key(h), {"name": h, "entries": {}})
                e = s["entries"].setdefault(sha, {
                    "meeting": m.get("title") or m.get("source_transcript", ""), "sha": sha,
                    "date": str(meta.get("created", "")), "time": str(meta.get("time", "")),
                    "transcript": m.get("source_transcript", ""), "topics": []})
                e["topics"].append(topic)
                for other in filed[i]:
                    if other != h:
                        together.setdefault(_key(h), {})[other] = together.setdefault(_key(h), {}).get(other, 0) + 1
    out = []
    for k, s in subjects.items():
        entries = sorted(s["entries"].values(), key=lambda e: (e["date"], e["time"]))
        also = sorted(together.get(k, {}), key=lambda o: (-together[k][o], o.casefold()))[:6]
        out.append({"name": s["name"], "meetings": len(entries), "see_also": also, "entries": entries})
    # Subjects that several meetings share come first; "Other" always last.
    out.sort(key=lambda s: (s["name"] == OTHER, -s["meetings"], s["name"].casefold()))
    return {"schema": 1, "generated": now_iso(), "indexed": indexed, "pending": pending, "subjects": out}


def markdown(doc: dict) -> str:
    L = ["# Subjects across meetings", "",
         "%d meeting%s indexed%s. Generated %s." % (
             doc["indexed"], "" if doc["indexed"] == 1 else "s",
             (", %d waiting to be filed (run `lma index`)" % doc["pending"]) if doc["pending"] else "",
             doc["generated"]),
         "",
         "The headings were chosen by the local model. Everything under them is copied from each "
         "meeting's verified notes; the time in brackets is where it was said in that transcript.", ""]
    shared = [s for s in doc["subjects"] if s["meetings"] > 1]
    single = [s for s in doc["subjects"] if s["meetings"] <= 1]
    if shared:
        L += ["## Subjects in more than one meeting", ""]
        L += ["- %s (%d)" % (s["name"], s["meetings"]) for s in shared]
        L.append("")
    if single:
        L += ["%d more subject%s came up in one meeting only; they are at the end, under "
              "\"In one meeting only\"." % (len(single), "" if len(single) == 1 else "s"), ""]
    for s in shared + single:
        if single and s is single[0]:
            L += ["# In one meeting only", ""]
        L += ["## %s" % s["name"], ""]
        if s["see_also"]:
            L += ["See also: " + ", ".join(s["see_also"]), ""]
        for e in s["entries"]:
            L += ["### %s (%s)" % (e["meeting"], e["date"] or "undated"), ""]
            for t in e["topics"]:
                L.append("- **%s** [%s] %s" % (t["title"], t["ts"], t["summary"]))
                for p in t["points"]:
                    tail = "; ".join(x for x in (p.get("speaker", ""), ("owner: " + p["owner"]) if p.get("owner") else "",
                                                 ("due: " + p["due"]) if p.get("due") else "") if x)
                    L.append("  - %s: %s [%s%s]" % (p["kind"], p["text"], p.get("ts", ""), (" " + tail) if tail else ""))
            L.append("")
    return "\n".join(L).rstrip() + "\n"
