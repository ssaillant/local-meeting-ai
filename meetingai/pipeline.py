"""End-to-end processing of one transcript.

    transcript -> chunks -> per-chunk extraction (LLM, JSON)
               -> deterministic quote verification -> de-duplication
               -> second-pass check of decisions/actions/deadlines (LLM)
               -> narrative synthesis from verified evidence only (LLM)
               -> citation check -> Markdown notes
"""
from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import cleanup, evidence, prompts, render
from .chunking import Chunk, build_chunks, split_long
from .config import Config
from .ollama import LLMError, OllamaClient, Truncated
from .state import DONE, FAILED, JobStore
from .transcript import (IN_PROGRESS, InvalidTranscript, Transcript, completion_state,
                         parse_file)
from .util import MetaLog, est_tokens, sha256_file, slug, write_json_private, write_private

CHECKED_TYPES = ("decision", "action_item", "deadline", "proposal_not_adopted")
MAX_SECOND_PASS = 60


GENERIC_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2}) (Call Recording|Voice Memo|File Import)$")
DATED_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}[ _T]\d{2}[-.:]\d{2}(?:[-.:]\d{2})?\s+(.+)$")


_TITLE_TAIL = {"and", "or", "of", "the", "a", "an", "for", "to", "in", "on", "with", "at", "by", "from", "about",
               "vs", "versus", "&"}


def clean_title(text: str, limit: int = 64) -> str:
    """Make model output safe and tidy as a title and as part of a file name."""
    t = text.strip().splitlines()[0] if text.strip() else ""
    t = re.sub(r"^(title\s*[:\-]\s*)", "", t, flags=re.I)
    t = t.strip(" \t\"'“”‘’*#`.")
    t = re.sub(r'["“”]', "", t)
    t = re.sub(r"[/\\:|<>?*\x00-\x1f]", " - ", t)
    t = re.sub(r"\s+", " ", t).strip(" -.")
    if len(t) > limit:
        # Too long: end at the last natural break, never in the middle of a phrase.
        cut = t[:limit + 1]
        brk = max(cut.rfind(" - "), cut.rfind(", "), cut.rfind("; "))
        t = cut[:brk] if brk >= limit // 2 else cut.rsplit(" ", 1)[0]
        t = t.rstrip(" -,.;")
    words = t.split(" ")
    while len(words) > 2 and words[-1].lower() in _TITLE_TAIL:     # "... reporting and"
        words.pop()
    return " ".join(words).rstrip(" -,.;")


def title_from_name(stem: str) -> str:
    """A user- or HushScribe-given descriptive name, minus its date prefix ('' if generic)."""
    if GENERIC_NAME.match(stem):
        return ""
    m = DATED_NAME.match(stem)
    return (m.group(1) if m else stem).strip()


class NotReady(Exception):
    pass


class SourceChanged(Exception):
    pass


@dataclass
class Result:
    status: str                      # "done" | "skipped"
    notes_path: Optional[Path]
    sha256: str
    model: str
    stats: Dict[str, object] = field(default_factory=dict)


def parse_json(content: str) -> dict:
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text)
    try:
        obj = json.loads(text)
    except ValueError:
        a, b = text.find("{"), text.rfind("}")
        if a < 0 or b <= a:
            raise ValueError("no JSON object in model output")
        obj = json.loads(text[a:b + 1])
    if not isinstance(obj, dict):
        raise ValueError("model output is not a JSON object")
    return obj


def _s(v: object) -> str:
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


def validate_items(raw_items: List[dict], chunk: Chunk, tr: Transcript) -> (List[dict], List[dict]):
    """Split model-proposed items into quote-verified and rejected."""
    ok, rejected = [], []
    speakers = tr.speakers
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        typ, statement = _s(raw.get("type")), _s(raw.get("statement"))
        if typ not in prompts.ITEM_TYPES or not statement:
            continue
        quote, ts = _s(raw.get("quote")).strip('"“”'), _s(raw.get("timestamp")).strip("[]")
        item = {
            "type": typ, "statement": statement, "reasoning": _s(raw.get("reasoning")),
            "basis": _s(raw.get("basis")) if _s(raw.get("basis")) in prompts.BASES else "interpretation",
            "owner": _s(raw.get("owner")), "due": _s(raw.get("due")),
            "quote": quote, "flags": [], "chunk": chunk.index, "who": _s(raw.get("who"))[:80],
            "claimed_ts": ts, "claimed_speaker": _s(raw.get("speaker")),
        }
        u, quality = evidence.locate_quote(quote, chunk.utterances, ts)
        if u is None:
            item["reason"] = ("quote too short to verify" if len(evidence.words(quote)) < evidence.MIN_QUOTE_WORDS
                              else "quoted words not found in the transcript")
            rejected.append(item)
            continue
        if ts and ts != u.ts:
            item["flags"].append("citation corrected from %s to where the quote actually occurs" % ts)
        if item["claimed_speaker"] and item["claimed_speaker"].lower() != u.speaker.lower():
            item["flags"].append("speaker corrected from model's '%s'" % item["claimed_speaker"][:40])
        item.update(ts=u.ts, speaker=u.speaker, idx=u.idx, seconds=u.seconds, quality=quality)
        if quality == "approx":
            snippet = " ".join(u.text.split()[:45])
            item["quote"] = snippet + ("…" if len(u.text.split()) > 45 else "")
            item["flags"].append("model's quote was inexact; transcript text shown instead")
        near = evidence.window(tr.utterances, u.idx)
        if u.speaker == "You" or (item["who"] and not name_spoken(item["who"], tr.utterances[:u.idx + 3])):
            item["who"] = ""          # a name the transcript does not contain is never shown
        if typ not in ("action_item",):
            item["owner"] = ""
        if typ not in ("action_item", "deadline"):
            item["due"] = ""
        if typ == "deadline" and not item["due"]:
            item["reason"] = "no deadline wording was given"
            rejected.append(item)
            continue
        if item["owner"] and not evidence.term_in_window(item["owner"], near, speakers):
            item["flags"].append("owner '%s' proposed by the model is not stated near the citation; removed" % item["owner"][:40])
            item["owner"] = ""
        if item["due"] and not evidence.term_in_window(item["due"], near, []):
            if typ == "deadline":
                item["reason"] = "deadline '%s' is not stated near the cited passage" % item["due"][:40]
                rejected.append(item)
                continue
            item["flags"].append("deadline '%s' proposed by the model is not stated near the citation; removed" % item["due"][:40])
            item["due"] = ""
        if typ == "action_item" and item["who"] and item["who"].lower() != "chair" \
                and item["owner"].lower() in ("", u.speaker.lower(), "i", "me", "we", "us", "speaker"):
            item["owner"] = item["who"]   # "I will send it" said under a shared label
        ok.append(item)
    return ok, rejected


_NAME_STOP = {"mr", "ms", "mrs", "dr", "prof", "professor", "the", "of", "and", "for", "from", "at", "chair",
              "director", "head", "senior", "policy", "analyst", "manager", "officer", "representative"}


def name_spoken(name: str, utts) -> bool:
    """True if the distinctive words of a name or organisation occur in these utterances."""
    tw = [w for w in evidence.words(name) if len(w) > 2 and w not in _NAME_STOP]
    if not tw:
        return name.strip().lower() in ("chair", "the chair", "moderator", "secretariat")
    hay = set(evidence.words(" ".join(u.text for u in utts)))
    return sum(1 for w in tw if w in hay) >= max(1, (len(tw) + 1) // 2)


def verify_people(raw: object, chunk: Chunk) -> List[dict]:
    """Introductions the model reported, kept only where the quoted words exist and contain the name."""
    out = []
    for p in raw if isinstance(raw, list) else []:
        if not isinstance(p, dict):
            continue
        name, quote = _s(p.get("name"))[:80], _s(p.get("quote")).strip('"“”')
        u, _ = evidence.locate_quote(quote, chunk.utterances, _s(p.get("timestamp")).strip("[]"))
        if not name or u is None or u.speaker == "You" or not name_spoken(name, chunk.utterances):
            continue
        by_ts = {x.ts: x for x in chunk.utterances}
        start = by_ts.get(_s(p.get("timestamp")).strip("[]"), u)
        if start.seconds < u.seconds or start.speaker == "You":
            start = u
        out.append({"name": name, "ts": start.ts, "seconds": start.seconds, "quote": quote})
    return out


def dedupe(items: List[dict]) -> List[dict]:
    """Remove repeats created by chunk overlap."""
    items = sorted(items, key=lambda i: (i["idx"], prompts.ITEM_TYPES.index(i["type"])))
    kept: List[dict] = []
    for it in items:
        dup = False
        for k in reversed(kept):
            if it["idx"] - k["idx"] > 1:
                break
            if k["type"] == it["type"] and difflib.SequenceMatcher(
                    None, k["statement"].lower(), it["statement"].lower()).ratio() > 0.72:
                dup = True
                break
        if not dup:
            kept.append(it)
    return kept


def clean_topics(raw: List[dict], chunk: Chunk, tr: Transcript) -> List[dict]:
    by_ts = tr.by_ts()
    out = []
    for t in raw:
        if not isinstance(t, dict) or not _s(t.get("title")):
            continue
        ts = _s(t.get("start")).strip("[]")
        if ts not in by_ts:
            ts = chunk.utterances[min(chunk.overlap, len(chunk.utterances) - 1)].ts
        out.append({"title": _s(t["title"]), "start": ts, "seconds": by_ts[ts][0].seconds,
                    "summary": _s(t.get("summary"))})
    return out


def merge_topics(topics: List[dict]) -> List[dict]:
    topics = sorted(topics, key=lambda t: t["seconds"])
    kept: List[dict] = []
    for t in topics:
        if kept and difflib.SequenceMatcher(None, kept[-1]["title"].lower(), t["title"].lower()).ratio() > 0.8:
            if len(t["summary"]) > len(kept[-1]["summary"]):
                kept[-1]["summary"] = t["summary"]
            continue
        kept.append(t)
    return kept


def evidence_lines(topics: List[dict], items: List[dict]) -> List[str]:
    rows = [(t["seconds"], 0, "TOPIC [%s] %s — %s" % (t["start"], t["title"], t["summary"])) for t in topics]
    for it in items:
        if it["type"] == "uncertain_passage":
            continue
        line = "- [%s %s] (%s; %s%s) %s" % (it["ts"], it["speaker"], it["type"].replace("_", " "), it["basis"],
                                            "; said by " + it["who"] if it.get("who") else "", it["statement"])
        if it["reasoning"]:
            line += " Reasoning: " + it["reasoning"]
        rows.append((it["seconds"], 1, line))
    return [r[2] for r in sorted(rows, key=lambda r: (r[0], r[1]))]


def tidy_sections(md: str) -> str:
    """Drop rule lines a model adds between sections, and fold a heading that repeats the
    previous one (written batch by batch, the same agenda item can be headed twice)."""
    out: List[str] = []
    last = ""
    for line in md.split("\n"):
        t = line.strip()
        if re.fullmatch(r"[-*_]{3,}", t):
            continue
        if t.startswith("#"):
            name = re.sub(r"[#*\s]+", " ", t).strip().lower()
            if name == last:
                continue
            last = name
            line = "### " + re.sub(r"^#+\s*|\*\*", "", t).strip()
        out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


ANALYSIS_LIMITS = {"what was at stake": 2, "positions": 8, "agreement and disagreement": 4,
                   "what was left open": 4, "what follows from this": 3}
_SENT = re.compile(r"(?<=[.!?\]])\s+(?=[A-Z“\"])")
_ABBREV = re.compile(r"(?:\b(?:Dr|Mr|Ms|Mrs|Prof|St|No|vs|etc|e\.g|i\.e)\.)$")


def _sentences(text: str) -> List[str]:
    """Sentences, with a citation that follows the full stop kept on its sentence and
    titles such as "Dr." not mistaken for an ending."""
    out: List[str] = []
    for part in _SENT.split(text.strip()):
        part = part.strip()
        if not part:
            continue
        if out and (evidence.CITE_RE.fullmatch(part.rstrip(".")) or _ABBREV.search(out[-1])):
            out[-1] += " " + part
        else:
            out.append(part)
    return out


def tighten_analysis(md: str) -> str:
    """Hold the analysis to its brief: a few sentences per heading. The model is asked for
    this and overshoots; the first sentences under a heading carry its point, so the rest is
    cut here, always at the end of a sentence."""
    out: List[str] = []
    head, used = "", 0
    for block in re.split(r"\n\s*\n", md.strip()):
        lines = block.split("\n")
        if lines[0].startswith("### "):
            head, used = lines[0][4:].strip().lower(), 0
            out.append(lines[0])
            block = "\n".join(lines[1:]).strip()
            if not block:
                continue
        if head not in ANALYSIS_LIMITS:
            out.append(block)
            continue
        kept = []
        for para in [p for p in block.split("\n") if p.strip()]:
            room = ANALYSIS_LIMITS[head] - used
            if room <= 0:
                break
            bullet = "- " if para.lstrip().startswith(("- ", "* ")) else ""
            sents = _sentences(para.lstrip("-* "))[:room]
            used += len(sents)
            kept.append(bullet + " ".join(sents))
        out.append("\n\n".join(kept) if head == "positions" else "\n".join(kept))
    return re.sub(r"\n{3,}", "\n\n", "\n\n".join(x for x in out if x.strip())).strip()


def trim_interpretations(md: str, keep: int = 4) -> str:
    """Keep at most `keep` of the model's own readings, and only those that cite the lines
    they rest on: an uncited interpretation cannot be checked, so it is not shown."""
    out, n = [], 0
    for line in md.split("\n"):
        t = line.strip().lstrip("-* ").strip()
        if t.lower().startswith("interpretation:"):
            if n >= keep or not evidence.CITE_RE.search(t):
                continue
            n += 1
        out.append(line)
    text = "\n".join(out)
    # A heading left with nothing under it goes too.
    text = re.sub(r"### Reading between the lines\s*(?=\n### |\Z)", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def batch_lines(lines: List[str], budget: int) -> List[str]:
    batches, cur, used = [], [], 0
    for l in lines:
        c = est_tokens(l) + 1
        if cur and used + c > budget:
            batches.append("\n".join(cur))
            cur, used = [], 0
        cur.append(l)
        used += c
    if cur:
        batches.append("\n".join(cur))
    return batches


class Pipeline:
    def __init__(self, cfg: Config, client: OllamaClient, jobs: JobStore, log: MetaLog,
                 progress: Callable[[str], None] = print):
        self.cfg, self.client, self.jobs, self.log, self.say = cfg, client, jobs, log, progress

    # -- LLM helpers --------------------------------------------------------
    # The part being written ("summary", "notes", "analysis") sets how freely the model words it.
    part: Optional[str] = None

    def _temp(self) -> Optional[float]:
        return float(getattr(self.cfg, self.part + "_temperature")) if self.part else None

    def _json_call(self, model: str, system: str, user: str, schema: dict, what: str,
                   max_tokens: Optional[int] = None) -> dict:
        last: Exception = LLMError("no attempt made")
        for _ in range(int(self.cfg.llm_retries) + 1):
            try:
                return parse_json(self.client.chat(model, system, user, schema=schema, max_tokens=max_tokens,
                                                   temperature=self._temp()))
            except Truncated:
                raise
            except (LLMError, ValueError) as exc:
                last = exc
        raise LLMError("%s: no valid JSON after %d attempts (%s)" % (
            what, int(self.cfg.llm_retries) + 1, type(last).__name__))

    def _text_call(self, model: str, system: str, user: str, what: str) -> str:
        last: Exception = LLMError("no attempt made")
        for _ in range(int(self.cfg.llm_retries) + 1):
            try:
                return self.client.chat(model, system, user, temperature=self._temp()).strip()
            except Truncated as exc:
                return exc.content.strip() + "\n\n_[This passage was cut off at the model's output limit.]_"
            except LLMError as exc:
                last = exc
        raise LLMError("%s failed after retries (%s)" % (what, type(last).__name__))

    # -- stages -------------------------------------------------------------
    def notes_path(self, source: Path, model: str) -> Path:
        return self.cfg.notes / ("%s.notes.%s.md" % (source.stem, slug(model)))

    def preserve_original(self, source: Path, sha: str) -> Path:
        dest = self.cfg.originals / ("%s__%s" % (sha[:12], source.name))
        if not dest.exists():
            tmp = dest.with_name("." + dest.name + ".tmp")
            shutil.copyfile(str(source), str(tmp))
            if sha256_file(tmp) != sha:
                tmp.unlink()
                raise SourceChanged("transcript changed while it was being copied")
            os.chmod(tmp, 0o400)
            os.replace(str(tmp), str(dest))
        return dest

    def _extract(self, model: str, chunks: List[Chunk], workdir: Path, short: str) -> List[dict]:
        params = {"n_chunks": len(chunks), "chunk_tokens": self.cfg.effective_chunk_tokens(),
                  "overlap": int(self.cfg.chunk_overlap_tokens), "v": 4}
        pfile = workdir / "params.json"
        if pfile.exists():
            try:
                same = json.loads(pfile.read_text()) == params
            except ValueError:
                same = False
            if not same:  # chunking changed: cached analyses no longer line up
                for f in workdir.glob("chunk_*.json"):
                    f.unlink()
        workdir.mkdir(parents=True, exist_ok=True)
        os.chmod(workdir, 0o700)
        os.chmod(workdir.parent, 0o700)
        write_json_private(pfile, params)
        out = []
        roster: List[dict] = []
        for ch in chunks:
            cfile = workdir / ("chunk_%03d.json" % ch.index)
            if cfile.exists():
                try:
                    out.append(json.loads(cfile.read_text(encoding="utf-8")))
                    roster += verify_people(out[-1].get("people"), ch)
                    self.say("  section %d/%d: reused saved analysis" % (ch.index + 1, len(chunks)))
                    continue
                except ValueError:
                    pass
            t0 = time.time()
            context = ""
            if roster:
                context += ("PEOPLE INTRODUCED BEFORE THIS SECTION (most recent last): %s.\nWhoever was speaking "
                            "at the end of the previous section is probably still speaking when this one begins.\n"
                            % "; ".join(p["name"] for p in roster[-8:]))
            # The glossary is NOT shown to the model. Listing its terms here once made the model
            # write about them in meetings where nobody had mentioned them; the glossary is applied
            # to the transcript text only, by plain replacement.
            data = self._extract_chunk(model, ch, ch.index + 1, len(chunks), context=context)
            write_json_private(cfile, data)
            out.append(data)
            roster += verify_people(data.get("people"), ch)
            secs = int(time.time() - t0)
            self.log.event("chunk_done", job=short, n=ch.index + 1, secs=secs, items=len(data["items"]))
            self.say("  section %d/%d (%s–%s): %d items in %ds" % (
                ch.index + 1, len(chunks), ch.start, ch.end, len(data["items"]), secs))
        return out

    def _extract_chunk(self, model: str, ch: Chunk, n: int, total: int, depth: int = 0, context: str = "") -> dict:
        """Extract one section; if the model runs out of output room, split the
        section in two and extract each half (dense passages need more room)."""
        note = ("The first %d lines repeat the end of the previous section for context.\n" % ch.overlap
                if ch.overlap else "")
        user = prompts.EXTRACT_USER.format(n=n, total=total, start=ch.start, end=ch.end,
                                           overlap_note=note, context=context, chunk=ch.text())
        try:
            data = self._json_call(model, prompts.EXTRACT_SYSTEM, user, prompts.EXTRACT_SCHEMA,
                                   "section %d" % n)
        except Truncated:
            if depth >= 3 or len(ch.utterances) < 2:
                raise LLMError("section %d: output limit reached even after splitting" % n)
            self.say("  section %d/%d is dense; analysing it in two halves" % (n, total))
            mid = len(ch.utterances) // 2
            a = self._extract_chunk(model, Chunk(ch.index, ch.utterances[:mid], min(ch.overlap, mid)), n, total,
                                    depth + 1, context)
            b = self._extract_chunk(model, Chunk(ch.index, ch.utterances[mid:], 0), n, total, depth + 1, context)
            return {"topics": a["topics"] + b["topics"], "items": a["items"] + b["items"],
                    "people": a["people"] + b["people"], "meeting_name": a["meeting_name"] or b["meeting_name"]}
        return {"topics": data.get("topics") or [], "items": data.get("items") or [],
                "people": data.get("people") or [], "meeting_name": _s(data.get("meeting_name"))}

    def _second_pass(self, model: str, items: List[dict], tr: Transcript) -> (List[dict], List[dict]):
        kept, rejected, checked = [], [], 0
        decisions = "\n".join("- [%s] %s" % (i["ts"], i["statement"]) for i in items if i["type"] == "decision")
        for it in items:
            if it["type"] not in CHECKED_TYPES or checked >= MAX_SECOND_PASS:
                kept.append(it)
                continue
            checked += 1
            wide = it["type"] == "proposal_not_adopted"
            excerpt = "\n".join(u.line() for u in evidence.window(tr.utterances, it["idx"], 2 if wide else 4,
                                                                  14 if wide else 4))
            extra = ""
            if wide and decisions:
                extra += "DECISIONS RECORDED LATER IN THIS MEETING:\n%s\n" % decisions
            if it["owner"]:
                extra += "CLAIMED OWNER: %s\n" % it["owner"]
            if it["due"]:
                extra += "CLAIMED DEADLINE: %s\n" % it["due"]
            try:
                v = self._json_call(model, prompts.VERIFY_SYSTEM, prompts.VERIFY_USER.format(
                    type=it["type"].replace("_", " "), statement=it["statement"], extra=extra,
                    excerpt=excerpt), prompts.VERIFY_SCHEMA, "verification", max_tokens=400)
                verdict, reason = _s(v.get("verdict")), _s(v.get("reason"))
            except LLMError:
                verdict, reason = "unchecked", ""
            if verdict == "unsupported" and wide:
                # The words were said (quote verified) but the transcript does not show the
                # proposal being turned down: keep it as a position, not as a rejection.
                it["type"] = "argument"
                it["flags"].append("the model listed this as a proposal that was not adopted, but the "
                                   "transcript does not show it being rejected or deferred; moved here")
                kept.append(it)
                continue
            if verdict == "unsupported":
                it["reason"] = "second-pass check: not supported by the cited passage" + (
                    " (%s)" % reason if reason else "")
                rejected.append(it)
                continue
            if verdict == "partial":
                it["flags"].append("second-pass check: only partly supported" + (" — " + reason if reason else ""))
            elif verdict != "supported":
                it["flags"].append("second-pass check could not be completed")
            it["second_pass"] = verdict
            kept.append(it)
        return kept, rejected

    def _batches(self, topics: List[dict], items: List[dict], bullets: bool = False) -> (List[str], int):
        """Evidence split into batches for one writing part. Parts that answer in short bullets
        (summary, notes) take as much evidence per call as fits, which on a long meeting means
        a third as many calls; flowing prose (analysis) needs room to write, so it gets less."""
        lines = evidence_lines(topics, items)
        budget = max(1000, int(self.cfg.context_tokens) - 1500 - self.cfg.effective_output_tokens())
        size = min(budget, 7000) if bullets else min(budget, max(800, int(self.cfg.effective_output_tokens() * 0.8)))
        return (batch_lines(lines, size) if lines else []), budget

    def _write_discussion(self, *a, **k):
        self.part = 'analysis'
        try:
            return self._write_discussion_inner(*a, **k)
        finally:
            self.part = None

    def _write_discussion_inner(self, model: str, topics: List[dict], items: List[dict]) -> str:
        """The Analysis tab: what the meeting adds up to (positions, agreement and disagreement,
        what is open, what follows), written with its own prompt from the verified evidence."""
        batches, budget = self._batches(topics, items)
        if not batches:
            return "_No substantive content was extracted from this transcript._"
        parts = []
        for i, b in enumerate(batches):
            self.say("  writing analysis %d/%d with %s" % (i + 1, len(batches), model))
            user = prompts.SYNTH_USER.format(n=i + 1, total=len(batches), evidence=b,
                                             cont=prompts.SYNTH_PART_NOTE if len(batches) > 1 else "")
            text = tidy_sections(self._text_call(model, prompts.SYNTH_SYSTEM, user, "analysis"))
            body = text.split("### Reading between the lines")[0]
            if len(evidence.CITE_RE.findall(body)) < 4 and len(body.split()) > 120:
                # Positions reported without references cannot be checked: ask once more.
                self.say("  the analysis lacked references; writing it again")
                again = tidy_sections(self._text_call(
                    model, prompts.SYNTH_SYSTEM, user + "\n\nIMPORTANT: your previous attempt left out the "
                    "citations. End every sentence about what someone said, wants or will do with its "
                    "[HH:MM:SS Speaker label] citation, under every heading.", "analysis"))
                if len(evidence.CITE_RE.findall(again.split("### Reading between the lines")[0])) > \
                        len(evidence.CITE_RE.findall(body)):
                    text = again
            parts.append(text)
        if len(parts) == 1:
            return tighten_analysis(trim_interpretations(parts[0]))
        # A long meeting is analysed in parts; fold them into one analysis.
        while len(parts) > 1:
            groups = batch_lines(parts, max(1500, budget - 600))
            if len(groups) >= len(parts):          # nothing can be combined within the context window
                break
            self.say("  combining the analysis (%d parts)" % len(parts))
            merged = []
            for g_parts in self._group(parts, max(1500, budget - 600)):
                if len(g_parts) == 1:
                    merged.append(g_parts[0])
                    continue
                text = tidy_sections(self._text_call(
                    model, prompts.ANALYSIS_MERGE_SYSTEM, prompts.ANALYSIS_MERGE_USER.format(
                        parts="\n\n".join("PART %d\n%s" % (k + 1, p) for k, p in enumerate(g_parts))),
                    "analysis merge"))
                # Keep the parts as they are if the model returned something unusable.
                merged.append(text if "### " in text and len(text.split()) >= 80 else "\n\n".join(g_parts))
            if len(merged) >= len(parts):
                break
            parts = merged
        return tighten_analysis(trim_interpretations("\n\n".join(parts)))

    @staticmethod
    def _group(parts: List[str], budget: int) -> List[List[str]]:
        """Consecutive parts packed into groups that fit the context window."""
        groups, cur, used = [], [], 0
        for p in parts:
            c = est_tokens(p) + 8
            if cur and used + c > budget:
                groups.append(cur)
                cur, used = [], 0
            cur.append(p)
            used += c
        if cur:
            groups.append(cur)
        return groups

    def _write_summary(self, *a, **k):
        self.part = 'summary'
        try:
            return self._write_summary_inner(*a, **k)
        finally:
            self.part = None

    def _write_summary_inner(self, model: str, topics: List[dict], items: List[dict]) -> str:
        """The Summary tab's overview: an opening line, then bullets per agenda item."""
        batches, budget = self._batches(topics, items, bullets=True)
        if not batches:
            return "- No substantive content was extracted from this transcript."

        def lst(types):
            rows = ["- [%s %s] %s" % (i["ts"], i.get("who") or i["speaker"], i["statement"])
                    for i in items if i["type"] in types]
            return "\n".join(rows) if rows else "(none)"
        sections = []
        for i, b in enumerate(batches):
            self.say("  writing summary %d/%d with %s" % (i + 1, len(batches), model))
            cont = ""
            heads = re.findall(r"^### (.+)$", "\n".join(sections), re.M)
            if heads:
                cont = ("This continues a summary already begun; its last heading was \"%s\". Continue under "
                        "that heading if the same item is still going, without repeating it.\n\n" % heads[-1])
            sections.append(self._text_call(model, prompts.EXEC_SYSTEM, prompts.EXEC_USER.format(
                n=i + 1, total=len(batches), evidence=b, cont=cont), "summary"))
        body = self._condense(model, tidy_sections("\n\n".join(x.strip() for x in sections)), budget)
        self.say("  writing the opening line")
        headline = self._text_call(model, prompts.HEADLINE_SYSTEM, prompts.HEADLINE_USER.format(
            sections="\n".join(batch_lines(evidence.CITE_RE.sub("", body).split("\n"), budget - 1200)[:1]),
            decisions=lst(("decision",)), actions=lst(("action_item",))), "opening line")
        headline = re.sub(r"\s+", " ", evidence.CITE_RE.sub("", headline)).strip(" #*-")
        return (headline + "\n\n" + body).strip()

    NOTES_FIELD_MAX = 12

    def _notes_kind(self, model: str, topics: List[dict], items: List[dict], tr: Transcript, people: List[dict]) -> str:
        """Interview or meeting, for the filing template."""
        counts: Dict[str, int] = {}
        for u in tr.utterances:
            counts[u.speaker] = counts.get(u.speaker, 0) + len(u.text.split())
        try:
            d = self._json_call(model, prompts.NOTES_KIND_SYSTEM, prompts.NOTES_KIND_USER.format(
                speakers=", ".join("%s %d words" % kv for kv in counts.items()),
                people="; ".join(p["name"] for p in people[:12]) or "(none)",
                topics="\n".join("- " + t["title"] for t in topics[:25]) or "(none)"),
                prompts.NOTES_KIND_SCHEMA, "notes kind", max_tokens=40)
            if d.get("kind") in prompts.NOTES_FIELDS:
                return d["kind"]
        except (LLMError, Truncated):
            pass
        return "interview" if len(people) <= 1 and len(counts) <= 2 and "You" in counts else "meeting"

    def _write_notes(self, *a, **k):
        self.part = 'notes'
        try:
            return self._write_notes_inner(*a, **k)
        finally:
            self.part = None

    def _write_notes_inner(self, model: str, topics: List[dict], items: List[dict], tr: Transcript,
                     people: List[dict], kind: Optional[str] = None) -> (str, str):
        """The Notes tab: the user's fixed filing template. Returns (markdown, kind). The field
        labels and their order are fixed here in code; the model only supplies the bullets."""
        batches, _ = self._batches(topics, items, bullets=True)
        kind = kind if kind in prompts.NOTES_FIELDS else self._notes_kind(model, topics, items, tr, people)
        fields = prompts.NOTES_FIELDS[kind]
        system = prompts.NOTES_INTERVIEW_SYSTEM if kind == "interview" else prompts.NOTES_MEETING_SYSTEM
        got: Dict[str, List[str]] = {k: [] for k, _ in fields}
        for i, b in enumerate(batches):
            self.say("  writing notes %d/%d with %s" % (i + 1, len(batches), model))
            try:
                d = self._json_call(model, system, prompts.NOTES_USER.format(n=i + 1, total=len(batches), evidence=b),
                                    prompts.notes_schema(kind), "notes", max_tokens=2500)
            except (LLMError, Truncated):
                continue
            for k, _ in fields:
                for raw in d.get(k) or []:
                    # A model sometimes packs several bullets into one string: '...]", "Next ...'
                    for x in re.split(r'"\s*,\s*"', str(raw)):
                        x = re.sub(r"\s+", " ", x).strip().strip('"').lstrip("-*• ").strip()
                        plain = evidence.CITE_RE.sub("", x).strip().lower()
                        # A bullet must point at the transcript; one that does not is not kept.
                        if len(plain) > 3 and evidence.CITE_RE.search(x) and x not in got[k] \
                                and not any(plain == evidence.CITE_RE.sub("", y).strip().lower() for y in got[k]):
                            got[k].append(x)
        for k, label in fields:          # a long meeting: keep the bullets that matter most
            if len(got[k]) > self.NOTES_FIELD_MAX:
                listing = "\n".join("%d. %s" % (n + 1, evidence.CITE_RE.sub("", x).strip()) for n, x in enumerate(got[k]))
                try:
                    d = self._json_call(model, prompts.NOTES_PICK_SYSTEM.format(n=self.NOTES_FIELD_MAX),
                                        "FIELD: %s\n\n%s\n\nReturn the JSON." % (label, listing),
                                        prompts.NOTES_PICK_SCHEMA, "notes shortening", max_tokens=200)
                    keep = sorted({n for n in d.get("keep") or [] if isinstance(n, int) and 1 <= n <= len(got[k])})
                    if len(keep) >= 3:
                        got[k] = [got[k][n - 1] for n in keep[:self.NOTES_FIELD_MAX]]
                except (LLMError, Truncated):
                    got[k] = got[k][:self.NOTES_FIELD_MAX]
        # Header block, from facts the program has (not from the model).
        m = tr.meta
        names: List[str] = []
        for p in people:
            if p["name"] not in names:
                names.append(p["name"])
        # Nobody introduced by name: show the labels, which become names once the user names them.
        who = "; ".join(names[:10]) or "; ".join(s for s in tr.speakers if s != "You") or "[not named in the transcript]"
        facts = [kind.capitalize(), str(m.get("created") or "[date not in transcript]"),
                 ("%s min" % str(m.get("duration")).split(":")[0].lstrip("0") or "0") if m.get("duration") else "",
                 str(m.get("source_app") or ""), "transcribed by HushScribe 2.0 on my side (no audio kept)"]
        out = [" · ".join(f for f in facts if f), "",
               "**Who:** " + who, "",
               "**Source:** on-device transcript from HushScribe 2.0, tidied (fillers removed, fragments joined). "
               "\"You\" is me; everyone on the other side shares one label, and names are taken from "
               "introductions in the transcript.", ""]
        for k, label in fields:
            bullets = list(got[k])
            if k == "follow_up":
                bullets.append(prompts.NOTES_LAST_FOLLOW_UP)
            if k == "actions":      # the template is written from my side
                bullets = [re.sub(r"^(You|The speaker)\s*:", "Me:", x) if "You]" in x else x for x in bullets]
            out.append("**%s**" % label)
            out += ["- " + x for x in bullets] if bullets else ["- " + ("No named individuals." if k == "pointed_to" else "None.")]
            out.append("")
        return "\n".join(out).strip(), kind

    def writers(self, model: str) -> (str, str):
        """(summary model, analysis model): the configured writers, else the notes model."""
        return (getattr(self.cfg, "summary_model", None) or model,
                getattr(self.cfg, "analysis_model", None) or model)

    NOTES_START, NOTES_END = "## Notes (my template)", "## 1. Executive summary"

    def _synthesize(self, model: str, topics: List[dict], items: List[dict]) -> (str, str):
        sm, am = self.writers(model)
        for m in {sm, am} - {model}:
            self.client.require_model(m)
        # Write first with the model that is already loaded, so models are swapped at most once.
        if am == model or sm != model:
            discussion = self._write_discussion(am, topics, items)
            summary = self._write_summary(sm, topics, items)
        else:
            summary = self._write_summary(sm, topics, items)
            discussion = self._write_discussion(am, topics, items)
        for m in {sm, am} - {model}:
            self.client.unload(m)
        return discussion, summary

    MD_PARTS = {"notes": ("## Notes (my template)", "## 1. Executive summary"),
                "summary": ("## 1. Executive summary", "## 2. Detailed substantive discussion"),
                "analysis": ("## 2. Detailed substantive discussion", "## 3. Main arguments and supporting reasoning")}

    def rewrite(self, source: Path, part: str, model: Optional[str] = None,
                notes_model: Optional[str] = None, kind: Optional[str] = None) -> Path:
        """Write the summary or the analysis again from the points already verified for this
        meeting. The transcript is not re-read by the model, so this takes minutes, not the
        whole run; `model` may differ from the one that made the notes."""
        if part not in self.MD_PARTS:
            raise ValueError("part must be 'summary', 'notes' or 'analysis'")
        cfg = self.cfg
        source = Path(source).expanduser().resolve()
        sha = sha256_file(source)
        done = [j for j in self.jobs.for_sha(sha) if j.get("status") == DONE
                and Path(j.get("notes_path", "x")).with_suffix(".json").is_file()]
        done.sort(key=lambda j: (j["model"] != (notes_model or cfg.model), j.get("updated", "")))
        if not done or (notes_model and done[0]["model"] != notes_model):
            raise NotReady("this recording has no notes yet; make notes first")
        job = done[0]
        md, side = Path(job["notes_path"]), Path(job["notes_path"]).with_suffix(".json")
        data = json.loads(side.read_text(encoding="utf-8"))
        writer = model or (self.writers(job["model"])[0 if part == "summary" else 1] if part != "notes"
                           else getattr(cfg, "notes_writer_model", None) or job["model"])
        self.client.require_model(writer)
        self.last_writer = writer
        tr = cleanup.meeting_only(cleanup.prepare(parse_file(source),
                                                  cleanup.load_glossary(cfg.config_dir / "glossary.txt")))
        by_ts = tr.by_ts()
        items = [dict({"reasoning": "", "basis": "explicit", "who": ""}, **i, seconds=by_ts[i["ts"]][0].seconds)
                 for i in data.get("items", []) if i.get("ts") in by_ts]
        topics = [dict(t, seconds=by_ts[t["start"]][0].seconds) for t in data.get("topics", []) if t.get("start") in by_ts]
        self.log.event("rewrite_start", job=sha[:12], model=writer, part=part)
        t0 = time.time()
        if part == "notes":
            people = [dict(p, seconds=by_ts[p["ts"]][0].seconds) for p in data.get("people", []) if p.get("ts") in by_ts]
            text, used_kind = self._write_notes(writer, topics, items, tr, people, kind or None)
            data["notes_kind"] = used_kind
        elif part == "summary":
            text = self._write_summary(writer, topics, items)
        else:
            text = self._write_discussion(writer, topics, items)
        text, _, _ = evidence.check_citations(text, tr)
        if sha256_file(source) != sha:
            raise SourceChanged("transcript was modified during processing; run again")
        data[{"summary": "summary_md", "notes": "notes_md", "analysis": "discussion_md"}[part]] = text.strip()
        data[part + "_model"] = writer
        write_json_private(side, data)
        body = md.read_text(encoding="utf-8")
        start, end = self.MD_PARTS[part]
        if start not in body and end in body:       # notes made before this part existed
            body = body.replace(end, start + "\n\n" + end, 1)
        if start in body and end in body:
            a, b = body.index(start), body.index(end)
            write_private(md, body[:a] + start + "\n\n" + text.strip() + "\n\n" + body[b:])
        self.log.event("rewrite_done", job=sha[:12], secs=int(time.time() - t0), part=part)
        return md

    SUMMARY_WORDS = 900       # a summary longer than this is cut down
    SUMMARY_SECTIONS, SUMMARY_BULLETS, SECTION_BULLETS = 12, 44, 6

    def _condense(self, model: str, body: str, budget: int) -> str:
        """Long meetings yield summary sections for every batch of evidence, which adds up to
        far too much. The model only chooses which bullets to keep and how to group them; the
        limits are enforced here and every kept bullet is copied unchanged."""
        if len(body.split()) <= self.SUMMARY_WORDS:
            return body
        bullets: List[str] = []
        listing: List[str] = []
        for line in body.split("\n"):
            line = line.strip()
            if line.startswith("### "):
                listing.append(line)
            elif line.startswith(("- ", "* ")):
                bullets.append(line[2:].strip())
                listing.append("%d. %s" % (len(bullets), evidence.CITE_RE.sub("", bullets[-1]).strip()))
        if len(bullets) <= self.SUMMARY_BULLETS:
            return body
        self.say("  shortening the summary")
        groups = batch_lines(listing, max(1500, budget - 800))
        chosen: List[dict] = []
        for g in groups:
            share = len(g.split("\n")) / float(len(listing))
            n_sec = max(2, int(round(self.SUMMARY_SECTIONS * share)))
            n_bul = max(6, int(round(self.SUMMARY_BULLETS * share)))
            # The limits are part of the output format, so the model cannot list everything.
            schema = json.loads(json.dumps(prompts.CONDENSE_SCHEMA))
            schema["properties"]["sections"].update(minItems=1, maxItems=n_sec)
            schema["properties"]["sections"]["items"]["properties"]["bullets"].update(
                minItems=1, maxItems=max(2, min(self.SECTION_BULLETS, -(-n_bul // max(1, n_sec - 2)))))
            try:
                data = self._json_call(model, prompts.CONDENSE_SYSTEM.format(sections=n_sec, bullets=n_bul),
                                       prompts.CONDENSE_USER.format(body=g), schema,
                                       "summary shortening", max_tokens=2500)
            except (LLMError, Truncated):
                return body
            used, left = set(), n_bul
            for sec in (data.get("sections") or [])[:n_sec]:
                nums = []
                for n in sec.get("bullets") or []:
                    if isinstance(n, int) and 1 <= n <= len(bullets) and n not in used \
                            and ("%d. " % n) in g and len(nums) < min(self.SECTION_BULLETS, left):
                        nums.append(n)
                        used.add(n)
                left -= len(nums)
                title = clean_title(_s(sec.get("title")), 80)
                if nums and title:
                    chosen.append({"title": title, "bullets": sorted(nums)})
        if sum(len(c["bullets"]) for c in chosen) < 5:
            return body
        chosen.sort(key=lambda c: c["bullets"][0])
        return "\n\n".join("### %s\n%s" % (c["title"], "\n".join("- " + bullets[n - 1] for n in c["bullets"]))
                           for c in chosen)

    def _title(self, model: str, source: Path, sha: str, topics: List[dict], summary: str,
               meeting_name: str = "", redo: bool = False) -> str:
        """Human-friendly meeting title. A title the user typed always wins; one this program
        made is kept unless the notes are being redone."""
        prior = [j for j in self.jobs.for_sha(sha) if j.get("title")]
        by_user = any(j.get("title_user") for j in prior)
        if prior and (by_user or not redo):
            return prior[0]["title"]
        named = title_from_name(source.stem)
        if named and not prior:           # a name the file already carried (not one we generated)
            return named
        title = ""
        heads = re.findall(r"^### (.+)$", summary, re.M) or [t["title"] for t in topics]
        if len(heads) > 14:               # the whole agenda, not just how the meeting began
            step = len(heads) / 14.0
            heads = [heads[int(i * step)] for i in range(14)]
        if heads:
            try:
                self.say("  naming the meeting")
                title = clean_title(self.client.chat(
                    model, prompts.TITLE_SYSTEM, prompts.TITLE_USER.format(
                        name=meeting_name or "(not stated)", headline=summary.strip().split("\n")[0][:400],
                        topics="\n".join("- " + h for h in heads)), max_tokens=40))
            except LLMError as exc:
                title = clean_title(getattr(exc, "content", ""))
        if len(title) < 3 and (meeting_name or topics):
            title = clean_title(meeting_name or topics[0]["title"])
        if len(title) < 3:
            kind = GENERIC_NAME.match(source.stem)
            title = prior[0]["title"] if prior else (kind.group(2) if kind else named or source.stem)
        return title

    def _rename(self, source: Path, title: str) -> Path:
        """Rename a generically named HushScribe transcript to carry its title."""
        m = GENERIC_NAME.match(source.stem)
        if not (self.cfg.rename_transcripts and m) or title in ("Call Recording", "Voice Memo", "File Import"):
            return source
        target = source.with_name("%s %s.md" % (m.group(1), title))
        n = 2
        while target.exists():
            target = source.with_name("%s %s (%d).md" % (m.group(1), title, n))
            n += 1
        try:
            source.rename(target)
        except OSError:
            return source
        return target

    # -- entry point --------------------------------------------------------
    def process(self, source: Path, model: Optional[str] = None, force: bool = False) -> Result:
        cfg = self.cfg
        model = model or cfg.model
        source = Path(source).expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError("no such transcript: %s" % source)
        state, reason = completion_state(source, int(cfg.settle_seconds))
        if state == IN_PROGRESS:
            raise NotReady("transcript is not finished yet: %s" % reason)
        sha = sha256_file(source)
        short = sha[:12]
        if self.jobs.is_done(sha, model) and not force:
            return Result("skipped", Path(self.jobs.get(sha, model)["notes_path"]), sha, model)
        self.jobs.start(sha, model, source)
        self.log.event("job_start", job=short, model=model)
        t0 = time.time()
        try:
            raw_tr = parse_file(source)
            # Notes are made from a tidied copy: fragments joined, fillers gone, asides left out.
            tr = cleanup.meeting_only(cleanup.prepare(
                raw_tr, cleanup.load_glossary(cfg.config_dir / "glossary.txt")))
            original = self.preserve_original(source, sha)
            self.client.require_model(model)
            eff = cfg.effective_chunk_tokens()
            tr.utterances = split_long(tr.utterances, max(40, eff // 2))
            chunks = build_chunks(tr.utterances, eff, int(cfg.chunk_overlap_tokens))
            self.say("Analysing %d utterances in %d section(s) with %s" % (
                len(tr.utterances), len(chunks), model))
            workdir = cfg.work / sha[:16] / slug(model)
            if force and workdir.exists():
                for f in workdir.glob("chunk_*.json"):
                    f.unlink()
            analyses = self._extract(model, chunks, workdir, short)

            items, rejected, topics, proposed = [], [], [], 0
            people: List[dict] = []
            meeting_name = ""
            for ch, data in zip(chunks, analyses):
                proposed += len(data["items"])
                for p in verify_people(data.get("people"), ch):
                    if not any(q["ts"] == p["ts"] for q in people):
                        people.append(p)
                name = _s(data.get("meeting_name"))[:90]
                if name and not meeting_name and name_spoken(name, ch.utterances):
                    meeting_name = name
                ok, bad = validate_items(data["items"], ch, tr)
                items += ok
                rejected += bad
                topics += clean_topics(data["topics"], ch, tr)
            # Safety net: a glossary term may appear in a point only if it is in this transcript.
            said = set(evidence.words(" ".join(u.text for u in tr.utterances)))
            absent = set()                    # the distinctive words of glossary terms nobody said
            for t in cleanup.glossary_terms(cfg.config_dir / "glossary.txt"):
                absent |= {w for w in evidence.words(t) if len(w) > 2 and not cleanup._is_common(w) and w not in said}
            for it in list(items):
                hit = next((w for w in evidence.words(it["statement"]) if w in absent), None)
                if hit:
                    items.remove(it)
                    it["reason"] = "mentions “%s”, which was not said in this meeting" % hit
                    rejected.append(it)
            items += evidence.suspect_passages(tr.utterances)
            items, topics = dedupe(items), merge_topics(topics)
            n_quote_ok = len(items)
            n_auto = sum(1 for i in items if i["basis"] == "heuristic")
            if cfg.llm_verify:
                self.say("  checking decisions, action items and deadlines against the transcript")
                items, bad2 = self._second_pass(model, items, tr)
                rejected += bad2
            discussion, summary = self._synthesize(model, topics, items)
            notes_md, notes_kind = self._write_notes(model, topics, items, tr, people)
            notes_md, _, _ = evidence.check_citations(notes_md, tr)
            discussion, d_ok, d_bad = evidence.check_citations(discussion, tr)
            summary, s_ok, s_bad = evidence.check_citations(summary, tr)

            if sha256_file(source) != sha:
                raise SourceChanged("transcript was modified during processing; run again")
            stats = {
                "utterances": len(tr.utterances), "chunks": len(chunks), "items_proposed": proposed,
                "items_quote_verified": n_quote_ok - n_auto, "items_kept": len(items) - n_auto,
                "items_auto": n_auto,
                "items_rejected": len(rejected), "citations_valid": d_ok + s_ok,
                "citations_invalid": d_bad + s_bad, "seconds": int(time.time() - t0),
                "completion": state, "llm_verify": bool(cfg.llm_verify),
            }
            title = self._title(model, source, sha, topics, summary, meeting_name, redo=force)
            previous = (self.jobs.get(sha, model) or {}).get("notes_path", "")
            source = self._rename(source, title)
            tr.path = source
            stats["seconds"] = int(time.time() - t0)
            md = render.render(tr, source.name, sha, original.name, model, cfg, topics, items,
                               rejected, discussion, summary, stats, title)
            out = self.notes_path(source, model)
            write_private(out, md)
            write_json_private(out.with_suffix(".json"), render.sidecar(
                tr, source.name, sha, original.name, model, cfg, topics, items, rejected,
                discussion, summary, stats, title, people))
            sm, am = self.writers(model)
            side = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
            side.update(notes_md=notes_md, notes_kind=notes_kind)
            if (sm, am) != (model, model):      # record who wrote which part
                side.update(summary_model=sm, analysis_model=am)
            write_json_private(out.with_suffix(".json"), side)
            body = out.read_text(encoding="utf-8")
            if self.NOTES_END in body:
                write_private(out, body.replace(self.NOTES_END, "%s\n\n%s\n\n%s" % (
                    self.NOTES_START, notes_md, self.NOTES_END), 1))
            if previous and Path(previous) != out:   # superseded output under the old name
                for old in (Path(previous), Path(previous).with_suffix(".json")):
                    if old.is_file() and old.parent == cfg.notes:
                        old.unlink()
            for j in self.jobs.for_sha(sha):         # other models' records follow the rename
                if j["model"] != model:
                    self.jobs.update(sha, j["model"], source_path=str(source))
        except BaseException as exc:
            msg = str(exc) if isinstance(exc, (InvalidTranscript, LLMError, SourceChanged)) else ""
            self.jobs.update(sha, model, status=FAILED,
                             error=("%s: %s" % (type(exc).__name__, msg)).rstrip(": "))
            self.log.event("job_failed", job=short, error=type(exc).__name__)
            raise
        self.jobs.update(sha, model, status=DONE, notes_path=str(out), error="", stats=stats,
                         source_path=str(source), title=title)
        self.log.event("job_done", job=short, secs=stats["seconds"], chunks=len(chunks),
                       kept=len(items), rejected=len(rejected))
        if title_from_name(source.stem) not in ("", title):
            # Redone notes produced a better title for a meeting this program had already named.
            from . import library
            try:
                library.rename(cfg, source, title, by_user=False)
                out = Path(self.jobs.__class__(cfg.state).get(sha, model)["notes_path"])
            except (ValueError, OSError):
                pass
        return Result("done", out, sha, model, stats)
