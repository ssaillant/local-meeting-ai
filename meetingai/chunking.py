"""Divide a transcript into overlapping chronological chunks."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List

from .transcript import Utterance
from .util import est_tokens

SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+")


@dataclass
class Chunk:
    index: int
    utterances: List[Utterance]
    overlap: int  # number of leading utterances repeated from the previous chunk

    @property
    def start(self) -> str:
        return self.utterances[0].ts

    @property
    def end(self) -> str:
        return self.utterances[-1].ts

    def text(self) -> str:
        return "\n".join(u.line() for u in self.utterances)

    def tokens(self) -> int:
        return est_tokens(self.text())


def split_long(utterances: List[Utterance], max_tokens: int) -> List[Utterance]:
    """Split any single utterance longer than max_tokens at sentence boundaries.

    Parts keep the original speaker and timestamp, so citations stay valid.
    Returned utterances are re-indexed.
    """
    out: List[Utterance] = []
    for u in utterances:
        if est_tokens(u.text) <= max_tokens:
            pieces = [u.text]
        else:
            pieces, cur = [], ""
            for sent in SENT_SPLIT.split(u.text):
                while est_tokens(sent) > max_tokens:  # one enormous sentence
                    cut = int(max_tokens * 3.2)
                    sp = sent.rfind(" ", 0, cut)
                    sp = sp if sp > 0 else cut
                    if cur:
                        pieces.append(cur)
                        cur = ""
                    pieces.append(sent[:sp])
                    sent = sent[sp:].lstrip()
                if cur and est_tokens(cur + " " + sent) > max_tokens:
                    pieces.append(cur)
                    cur = sent
                else:
                    cur = (cur + " " + sent).strip()
            if cur:
                pieces.append(cur)
        for p in pieces:
            out.append(Utterance(len(out), u.speaker, u.ts, u.seconds, p))
    return out


def build_chunks(utterances: List[Utterance], max_tokens: int, overlap_tokens: int) -> List[Chunk]:
    """Greedy chronological packing with utterance-level overlap.

    Every utterance appears in at least one chunk; order is preserved.
    """
    if max_tokens < 50:
        raise ValueError("max_tokens too small")
    overlap_tokens = min(overlap_tokens, max_tokens // 3)
    utts = split_long(utterances, max(40, max_tokens // 2))
    costs = [est_tokens(u.line()) + 1 for u in utts]
    chunks: List[Chunk] = []
    i, n = 0, len(utts)
    carried = 0
    start = 0
    while i < n:
        total = sum(costs[start:i])
        j = i
        while j < n and (total + costs[j] <= max_tokens or j == i):
            total += costs[j]
            j += 1
        chunks.append(Chunk(len(chunks), utts[start:j], carried))
        if j >= n:
            break
        # Walk back from j to build the overlap for the next chunk.
        k, ov = j, 0
        while k > start + 1 and ov + costs[k - 1] <= overlap_tokens:
            k -= 1
            ov += costs[k]
        carried = j - k
        start, i = k, j
    return chunks
