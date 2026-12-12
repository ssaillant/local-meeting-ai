"""How long things took: speaking time and pace per speaker, and, for a capture in which one
person does nearly all the talking (a talk rehearsal), the time of each part between pauses.

No audio is involved. Transcripts made by the patched recorder since 2026-12-12 carry, for each
piece, the exact start and length of the speech (from the first to the last recognised word), and
those are used as they are. Older transcripts only have the clock time at which each piece
finished, to the second, so there starts and pauses are estimates, good to a few seconds: totals
over a whole talk are close, a single short part can be off by several seconds.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from .cleanup import SPEECH_RATE, mark_echo
from .transcript import Transcript

MAX_PIECE = 15.0            # the recorder never transcribes more than about 14 s in one piece
PAUSE = 4.0                 # a silence at least this long ends a part of a talk
MIN_PART = 20.0             # shorter parts are joined to the one before
SOLO_SHARE = 0.85           # one voice with this share of the speaking time: treated as a talk
OPENING_WORDS = 9


def _durations(pieces: list, rate: float) -> None:
    """Fill in each piece's duration and the pause before it. Pieces of the microphone and of the
    other side are transcribed separately, so each is measured against its own side's last piece."""
    last: Dict[bool, int] = {}
    for p in pieces:
        guess = min(MAX_PIECE, max(1.0, p["words"] / rate))
        side = p["speaker"] == "You"
        gap = p["end"] - last[side] if side in last else None
        if gap is not None and 0 < gap <= guess * 1.3 + 1:
            p["dur"], p["pause"], p["measured"] = float(gap), 0.0, True     # spoken without a break
        else:
            p["dur"], p["measured"] = guess, False
            p["pause"] = max(0.0, gap - guess) if gap is not None else 0.0
        last[side] = p["end"]


def _wpm(words: int, seconds: float) -> int:
    return int(round(words * 60 / seconds)) if seconds >= 5 else 0


def measure(tr: Transcript, names: Optional[Dict[str, str]] = None) -> dict:
    """Timing of a transcript as parsed from the file (before paragraphs are joined)."""
    names = names or {}
    echo = mark_echo(tr.utterances)
    kept = [u for u, e in zip(tr.utterances, echo) if not e and u.text.split()]
    pieces = [{"speaker": u.speaker, "end": u.seconds, "words": len(u.text.split()), "text": u.text}
              for u in kept]
    if not pieces:
        return {"length": 0, "speaking": 0, "words": 0, "wpm": 0, "solo": False, "exact": False,
                "speakers": [], "parts": [], "pauses": []}

    exact = all(u.start is not None and u.dur is not None and u.dur > 0 for u in kept)
    if exact:
        # Measured by the recorder: nothing to estimate.
        last: Dict[bool, float] = {}
        for p, u in zip(pieces, kept):
            side = u.speaker == "You"
            p["dur"], p["end"], p["measured"] = u.dur, u.start + u.dur, True
            p["pause"] = max(0.0, u.start - last[side]) if side in last else 0.0
            last[side] = max(last.get(side, 0.0), p["end"])
    else:
        _durations(pieces, SPEECH_RATE)
        # Second pass with this recording's own pace, taken from the stretches spoken without a break.
        sure = [p for p in pieces if p["measured"]]
        if sum(p["dur"] for p in sure) >= 30:
            _durations(pieces, min(4.5, max(1.2, sum(p["words"] for p in sure) / sum(p["dur"] for p in sure))))

    start = min(p["end"] - p["dur"] for p in pieces)
    length = max(p["end"] for p in pieces) - start
    order: List[str] = []
    for p in pieces:
        if p["speaker"] not in order:
            order.append(p["speaker"])
    total = sum(p["dur"] for p in pieces)
    speakers = []
    for label in order:
        mine = [p for p in pieces if p["speaker"] == label]
        secs, words = sum(p["dur"] for p in mine), sum(p["words"] for p in mine)
        speakers.append({"label": names.get(label, label), "seconds": int(round(secs)), "words": words,
                         "wpm": _wpm(words, secs), "share": int(round(100 * secs / total)) if total else 0})
    top = max(speakers, key=lambda s: s["seconds"])
    solo = total > 0 and top["seconds"] / total >= SOLO_SHARE and top["seconds"] >= 30

    parts: List[dict] = []
    pauses: List[dict] = []
    if solo:
        main = [p for p in pieces if names.get(p["speaker"], p["speaker"]) == top["label"]]
        groups: List[List[dict]] = []
        for p in main:
            if groups and p["pause"] < PAUSE:
                groups[-1].append(p)
            else:
                groups.append([p])
                if len(groups) > 1:
                    pauses.append({"at": int(round(p["end"] - p["dur"] - p["pause"] - start)),
                                   "seconds": int(round(p["pause"]))})
        merged: List[List[dict]] = []
        for g in groups:
            if merged and sum(p["dur"] for p in g) < MIN_PART:
                merged[-1].extend(g)
            else:
                merged.append(g)
        if len(merged) > 1 and sum(p["dur"] for p in merged[0]) < MIN_PART:
            merged[1] = merged[0] + merged[1]
            merged.pop(0)
        for g in merged:
            words = sum(p["words"] for p in g)
            begin = g[0]["end"] - g[0]["dur"]
            spoken = sum(p["dur"] for p in g)
            opening = " ".join(" ".join(p["text"] for p in g).split()[:OPENING_WORDS])
            parts.append({"at": int(round(begin - start)), "seconds": int(round(g[-1]["end"] - begin)),
                          "words": words, "wpm": _wpm(words, spoken), "opening": opening})
        pauses = sorted(pauses, key=lambda x: -x["seconds"])[:5]

    words = sum(p["words"] for p in pieces)
    return {"length": int(round(length)), "speaking": int(round(min(total, length) if solo else total)),
            "words": words, "wpm": top["wpm"] if solo else _wpm(words, total), "solo": solo, "exact": exact,
            "speakers": speakers, "parts": parts, "pauses": pauses}
