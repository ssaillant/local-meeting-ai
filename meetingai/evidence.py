"""Deterministic evidence checks.

The LLM proposes items with a timestamp and a verbatim quote. Nothing reaches
the notes as "verified" unless this module finds the quote in the transcript.
"""
from __future__ import annotations

import difflib
import re
from typing import Dict, List, Optional, Tuple

from .transcript import Transcript, Utterance

_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
CITE_RE = re.compile(r"\[(\d{2}:\d{2}:\d{2})(?:\s*[–-]\s*\d{2}:\d{2}:\d{2})?(?:[\s,]+([^\]\[]{1,60}?))?\]")
MIN_QUOTE_WORDS = 4


def words(text: str) -> List[str]:
    return _WORD.findall(text.lower().replace("’", "'"))


def _coverage(q: List[str], u: List[str]) -> Tuple[float, float]:
    """(longest contiguous match, total in-order match) as fractions of the quote."""
    if not q or not u:
        return 0.0, 0.0
    sm = difflib.SequenceMatcher(None, q, u, autojunk=False)
    blocks = [b for b in sm.get_matching_blocks() if b.size]
    if not blocks:
        return 0.0, 0.0
    longest = max(b.size for b in blocks)
    total = sum(b.size for b in blocks)
    # The matched words must sit close together in the transcript, not be
    # common words scattered across a long utterance.
    span = blocks[-1].b + blocks[-1].size - blocks[0].b
    if span > 1.5 * len(q) + 2:
        return longest / len(q), 0.0
    return longest / len(q), total / len(q)


def match_quality(quote: str, text: str) -> str:
    """'exact' | 'approx' | '' — how well `quote` is supported by `text`."""
    q, u = words(quote), words(text)
    if len(q) < MIN_QUOTE_WORDS:
        return ""
    joined_q, joined_u = " ".join(q), " ".join(u)
    if joined_q in joined_u:
        return "exact"
    longest, total = _coverage(q, u)
    if longest >= 0.4 and longest * len(q) >= 3 and total >= 0.85:
        return "approx"
    return ""


def locate_quote(quote: str, utterances: List[Utterance], hint_ts: str = "") -> Tuple[Optional[Utterance], str]:
    """Find the utterance that contains the quote. Prefers the hinted timestamp.

    Also tries each utterance joined with its successor, since a quote may
    straddle a split utterance. Returns (utterance, quality).
    """
    if len(words(quote)) < MIN_QUOTE_WORDS:
        return None, ""
    order = sorted(range(len(utterances)), key=lambda i: (utterances[i].ts != hint_ts, i))
    best: Tuple[Optional[Utterance], str] = (None, "")
    for i in order:
        u = utterances[i]
        q = match_quality(quote, u.text)
        if not q and i + 1 < len(utterances) and utterances[i + 1].speaker == u.speaker:
            q = match_quality(quote, u.text + " " + utterances[i + 1].text)
        if q == "exact":
            return u, q
        if q == "approx" and best[0] is None:
            best = (u, q)
    return best


_MARKERS = re.compile(r"[\[(](inaudible|unintelligible|crosstalk|blank[_ ]audio|music|noise)[\])]", re.I)


def suspect_passages(utterances: List[Utterance]) -> List[dict]:
    """Rule-based flags for likely recognition errors, independent of the LLM:
    an immediately repeated phrase of 2-4 words, or a recogniser marker."""
    out = []
    for u in utterances:
        w, why = words(u.text), ""
        for n in (4, 3, 2):
            for i in range(len(w) - 2 * n + 1):
                if w[i:i + n] == w[i + n:i + 2 * n] and any(len(x) > 3 for x in w[i:i + n]):
                    why = "The phrase “%s” is repeated back to back" % " ".join(w[i:i + n])
                    break
            if why:
                break
        if not why and _MARKERS.search(u.text):
            why = "The recogniser marked part of this line as unclear"
        if why:
            text = u.text.split()
            out.append({"type": "uncertain_passage", "basis": "heuristic", "reasoning": "",
                        "statement": why + ", which may indicate a recognition error or a restart in speech.",
                        "quote": " ".join(text[:45]) + ("…" if len(text) > 45 else ""),
                        "ts": u.ts, "speaker": u.speaker, "idx": u.idx, "seconds": u.seconds,
                        "owner": "", "due": "", "flags": [], "quality": "exact"})
    return out


def window(tr_utts: List[Utterance], idx: int, before: int = 3, after: int = 3) -> List[Utterance]:
    return tr_utts[max(0, idx - before): idx + after + 1]


def term_in_window(term: str, utts: List[Utterance], speakers: List[str]) -> bool:
    """True if a claimed owner/deadline is grounded in the nearby transcript."""
    t = term.strip()
    if not t:
        return True
    if t.lower() in (s.lower() for s in speakers):
        return True
    tw = [w for w in words(t) if len(w) > 2 and w not in ("the", "next", "this", "end", "and")]
    if not tw:
        tw = words(t)
    hay = set(words(" ".join(u.text for u in utts)))
    hits = sum(1 for w in tw if w in hay)
    return bool(tw) and hits >= max(1, (len(tw) + 1) // 2)


_GROUP = re.compile(r"\[(\d{2}:\d{2}:\d{2}[^\]\[]*?[;,]\s*\d{2}:\d{2}:\d{2}[^\]\[]*)\]")


def split_grouped_citations(markdown: str) -> str:
    """Rewrite "[14:02:39 A; 14:05:55 B]" as "[14:02:39 A] [14:05:55 B]" so that
    every reference is checked on its own."""
    def repl(m: "re.Match[str]") -> str:
        parts = re.split(r"[;,]\s*(?=\d{2}:\d{2}:\d{2})", m.group(1))
        return " ".join("[%s]" % p.strip() for p in parts if p.strip())
    return _GROUP.sub(repl, markdown)


def check_citations(markdown: str, tr: Transcript) -> Tuple[str, int, int]:
    """Validate [HH:MM:SS Speaker] citations in generated prose.

    Returns (annotated markdown, valid count, invalid count). Invalid
    citations are marked in place rather than silently removed.
    """
    by_ts: Dict[str, List[Utterance]] = tr.by_ts()
    known = {s.lower() for s in tr.speakers}
    counts = {"ok": 0, "bad": 0}

    def repl(m: "re.Match[str]") -> str:
        ts, spk = m.group(1), (m.group(2) or "").strip()
        hits = by_ts.get(ts)
        if not hits:
            counts["bad"] += 1
            return "[%s%s ⚠ timestamp not in transcript]" % (ts, (" " + spk) if spk else "")
        if spk and spk.lower() in known and spk.lower() not in {u.speaker.lower() for u in hits}:
            counts["bad"] += 1
            return "[%s %s ⚠ transcript shows %s at this time]" % (
                ts, spk, " / ".join(sorted({u.speaker for u in hits})))
        counts["ok"] += 1
        return m.group(0)

    named_labels = [s for s in tr.speakers if s.lower() not in ("you", "them")]

    def check_sentence(sentence: str) -> str:
        """Flag a sentence that names one speaker but cites another speaker's line."""
        prose = CITE_RE.sub(" ", sentence)
        named = {l for l in named_labels if re.search(r"(?<![\w])%s(?![\w])" % re.escape(l), prose)}
        if len(named) != 1:
            return CITE_RE.sub(repl, sentence)
        who = next(iter(named))

        def repl2(m: "re.Match[str]") -> str:
            out = repl(m)
            spk = (m.group(2) or "").strip()
            if out == m.group(0) and spk and spk.lower() in known and spk != who:
                counts["ok"] -= 1
                counts["bad"] += 1
                return "[%s %s ⚠ sentence names %s but cites a line spoken by %s]" % (m.group(1), spk, who, spk)
            return out
        return CITE_RE.sub(repl2, sentence)

    markdown = split_grouped_citations(markdown)
    parts = re.split(r"(?<=[.!?\]])(\s+)(?=[A-Z#*\-])", markdown)
    return "".join(p if p.isspace() else check_sentence(p) for p in parts), counts["ok"], counts["bad"]
