"""Make a raw recogniser transcript readable before it is shown or summarised.

The transcript file on disk is never changed. `prepare()` returns a tidied copy:

  1. pieces of your speech that overlap the remote audio are marked as asides
     (you were not addressing the meeting: rehearsing, talking to someone in the
     room, or the microphone picking up the loudspeaker);
  2. the short pieces the recorder writes are joined into paragraphs, repairing
     the artificial sentence breaks and repeated words at the joins;
  3. fillers and stutters are removed, spelled-out numbers become digits;
  4. the user's glossary corrects terms the recogniser habitually mishears.

Everything here is deterministic: no words are added except glossary
replacements and digits, and nothing is sent anywhere.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .transcript import Transcript, Utterance

ASIDE = "You (aside)"
SPEECH_RATE = 2.6            # words per second, to estimate when a piece started
PARA_WORDS = 70              # start a new paragraph at a sentence end after this many words
PARA_HARD = 130
JOIN_GAP = 25                # seconds of silence that always start a new paragraph

# ---------------------------------------------------------------- fillers ----

_FILLER = re.compile(r"(?<![\w'-])(?:u+h+m*|u+m+|e+r+m*|a+h+|h+m+|m+h+m+|mm+(?:-hmm+)?|uh-huh)(?![\w'-])[,.]?\s*", re.I)
_STUTTER = re.compile(r"\b([A-Za-z']+)(?:[,]?\s+\1\b)+", re.I)
KEEP_DOUBLE = {"that", "had", "is", "very", "really", "so", "no", "bye", "thank"}


def scrub(text: str) -> str:
    """Remove fillers and immediate word repetitions; tidy the punctuation left behind."""
    t = _FILLER.sub("", " " + text + " ")

    def stutter(m: "re.Match[str]") -> str:
        w = m.group(1)
        return m.group(0) if w.lower() in KEEP_DOUBLE or w.lower() in _CARD else w
    t = _STUTTER.sub(stutter, t)
    t = re.sub(r"\s+([,.;:?!])", r"\1", t)
    t = re.sub(r"([,;:])(?:\s*[,;:])+", r"\1", t)
    t = re.sub(r"([.?!])(?:\s*[.,])+", r"\1", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"^[,;:.]\s*", "", t)
    t = re.sub(r"([.?!]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)
    return t[:1].upper() + t[1:] if t else t


# ---------------------------------------------------------------- numbers ----

_UNITS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen".split())}
_TENS = {w: (i + 2) * 10 for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_SCALES = {"hundred": 100, "thousand": 1000, "million": 10 ** 6, "billion": 10 ** 9}
_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8,
        "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12}
_ORD.update({w + "th": v for w, v in _UNITS.items() if v >= 13})
_ORD.update({w[:-1] + "ieth": v for w, v in _TENS.items()})
_CARD = dict(_UNITS, **_TENS)
_NUMWORD = "(?:%s)" % "|".join(sorted(list(_CARD) + list(_SCALES), key=len, reverse=True))
_ORDWORD = "(?:%s)" % "|".join(sorted(_ORD, key=len, reverse=True))
_NUM_SEQ = re.compile(r"\b(?:(?:a\s+(?=hundred|thousand|million|billion))?%s(?:[\s-]+(?:and\s+)?%s)*(?:[\s-]+%s)?|%s)\b" % (_NUMWORD, _NUMWORD, _ORDWORD, _ORDWORD),
                      re.I)


def _value(tokens: List[str]) -> Optional[int]:
    """Integer value of a run of cardinal number words, or None if it is not one number."""
    if tokens and tokens[0] in ("nineteen", "twenty") and len(tokens) in (2, 3):
        # a year said as two pairs: "twenty twenty four", "nineteen ninety"
        second = _TENS.get(tokens[1]) or (_UNITS[tokens[1]] if 10 <= _UNITS.get(tokens[1], 0) <= 19 else None)
        unit = _UNITS.get(tokens[2], 0) if len(tokens) == 3 else 0
        if second and (len(tokens) == 2 or (second >= 20 and 1 <= unit <= 9)):
            return (19 if tokens[0] == "nineteen" else 20) * 100 + second + unit
    total, cur, prev = 0, 0, ""
    for t in tokens:
        if t in _UNITS:
            if prev == "unit" or (prev == "tens" and _UNITS[t] >= 10):
                return None
            cur, prev = cur + _UNITS[t], "unit"
        elif t in _TENS:
            if prev in ("unit", "tens"):
                return None
            cur, prev = cur + _TENS[t], "tens"
        elif t == "hundred":
            cur, prev = (cur or 1) * 100, "hundred"
        else:
            total, cur, prev = total + (cur or 1) * _SCALES[t], 0, "scale"
    return total + cur


def _suffix(n: int) -> str:
    return "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def numbers(text: str) -> str:
    """Write spelled-out numbers of 10 and above as digits ("fifty three" -> "53")."""
    def repl(m: "re.Match[str]") -> str:
        raw = m.group(0)
        tokens = [t for t in re.split(r"[\s-]+", raw.lower()) if t and t != "and"]
        article = tokens[0] == "a"
        tokens = tokens[1:] if article else tokens
        if tokens[-1] in _ORD:
            base = _value(tokens[:-1]) if len(tokens) > 1 else 0
            o = _ORD[tokens[-1]]
            if base is None or (base and (base % 10 or o >= 10) and base % 100):
                return raw
            n = base + o
            return "%d%s" % (n, _suffix(n)) if n >= 10 else raw
        if len(tokens) > 1 and tokens[-1] in ("million", "billion"):
            head = _value(tokens[:-1])
            if head is not None and 0 < head < 1000:
                return "%d %s" % (head, tokens[-1])
        n = _value(tokens)
        if n is None or n < 10 or (len(tokens) == 1 and tokens[0] in _SCALES and not article):
            return raw
        return "{:,}".format(n) if n >= 10000 else str(n)
    out = _NUM_SEQ.sub(repl, text)
    out = re.sub(r"\b(%s|\d+) point (%s|\d)\b" % ("|".join(list(_UNITS)[:10]), "|".join(list(_UNITS)[:10])),
                 lambda m: "%s.%s" % (_UNITS.get(m.group(1).lower(), m.group(1)), _UNITS.get(m.group(2).lower(), m.group(2))),
                 out, flags=re.I)
    return re.sub(r"\b(\d[\d,]*(?:\.\d+)?) percent\b", r"\1%", out)


# --------------------------------------------------------------- glossary ----

def load_glossary(path: Path) -> List[Tuple["re.Pattern[str]", str]]:
    """Read "heard = meant" lines (one per line, # for comments)."""
    rules: List[Tuple["re.Pattern[str]", str]] = []
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return rules
    for line in lines:
        line = line.split("#", 1)[0].strip()
        if "=" not in line:
            continue
        heard, meant = (x.strip() for x in line.split("=", 1))
        if heard and meant:
            pat = r"(?<![\w])%s(?![\w])" % re.sub(r"\\?\s+", r"[\\s-]+", re.escape(heard))
            rules.append((re.compile(pat, re.I), meant))
    return rules


def glossary_terms(path: Path) -> List[str]:
    """The correct spellings in the glossary, for the model to use."""
    seen: List[str] = []
    for _, meant in load_glossary(path):
        if meant not in seen:
            seen.append(meant)
    return seen


def apply_glossary(text: str, rules: List[Tuple["re.Pattern[str]", str]]) -> str:
    for pat, meant in rules:
        text = pat.sub(lambda _m, r=meant: r, text)
    return text


# ----------------------------------------------------------------- asides ----

BACKCHANNEL = {"yeah", "yes", "yep", "ok", "okay", "right", "exactly", "sure", "mm", "hmm", "mhm", "uh", "um",
               "well", "so", "also", "oh", "ah", "no", "mm-hmm"}


def _span(u: Utterance) -> Tuple[float, float]:
    """Estimated (start, end) of a piece: its timestamp is when it finished."""
    n = len(u.text.split())
    return u.seconds - max(1.0, n / SPEECH_RATE) - 0.5, float(u.seconds)


ECHO_WINDOW = 25             # seconds either side in which to look for the same words
ECHO_MATCH = 0.5             # share of a microphone piece's words that must repeat the remote audio


def mark_echo(utts: List[Utterance]) -> List[bool]:
    """True for each "You" piece that merely repeats what was playing through the loudspeakers
    (a video, or a call without headphones): the microphone heard the speakers, nobody in the
    room said it. Judged from the words, which match the remote side's at the same moment."""
    import difflib
    word = re.compile(r"[a-z0-9']+")
    remote = [(u.seconds, word.findall(u.text.lower())) for u in utts if u.speaker != "You"]
    flags: List[bool] = []
    lo = 0
    for u in utts:
        if u.speaker != "You" or not remote:
            flags.append(False)
            continue
        w = word.findall(u.text.lower())
        while lo < len(remote) and remote[lo][0] < u.seconds - ECHO_WINDOW:
            lo += 1
        near: List[str] = []
        for sec, rw in remote[lo:]:
            if sec > u.seconds + ECHO_WINDOW:
                break
            near += rw
        if not w or not near:
            flags.append(False)
            continue
        if len(w) < 4:      # too short to compare word order: every word must be there
            flags.append(all(x in near for x in w) and len(w) >= 2)
            continue
        sm = difflib.SequenceMatcher(None, w, near, autojunk=False)
        same = sum(b.size for b in sm.get_matching_blocks() if b.size >= 2)
        flags.append(same >= ECHO_MATCH * len(w))
    return flags


def mark_asides(utts: List[Utterance]) -> List[bool]:
    """True for each "You" piece spoken while the remote side was also speaking."""
    remote = [_span(u) for u in utts if u.speaker != "You"]
    flags: List[bool] = []
    for u in utts:
        if u.speaker != "You" or not remote:
            flags.append(False)
            continue
        a, b = _span(u)
        short = (b - a) < 2.5
        if short:   # too brief to time reliably: the remote speech must clearly surround it
            flags.append(any(ra <= a - 1.0 and rb >= b + 1.0 for ra, rb in remote))
            continue
        overlap = sum(max(0.0, min(b, rb) - max(a, ra)) for ra, rb in remote if rb > a and ra < b)
        flags.append(overlap >= 0.6 * (b - a))
    # A lone flagged or unflagged piece inside a run of the other kind follows the run.
    you = [i for i, u in enumerate(utts) if u.speaker == "You"]
    for k in range(1, len(you) - 1):
        p, c, n = you[k - 1], you[k], you[k + 1]
        if flags[p] == flags[n] != flags[c] and utts[n].seconds - utts[p].seconds <= 40:
            flags[c] = flags[p]
    return flags


# ------------------------------------------------------------ paragraphs ----

NO_END = set("a an the of to in on at for from with by and or but nor so that which who whose whom this these those "
             "is are was were be been being am do does did has have had will would can could should may might must "
             "we i you they he she it our my your their its his her as if than then because while when where not "
             "very also about into over under between through during including such both each every any some more "
             "most other another one two three".split())
LOWER_OK = NO_END | set("there here what how why well now yes no okay first second third next please thank thanks "
                        "let lets let's so just only even still already".split())
_HANDOVER = re.compile(r"(?:the floor is yours|you have the floor|over to you|please go ahead)[.!]?\s+", re.I)
_SENT_END = re.compile(r"[.?!…][\"”')\]]?$")


OPENERS = set("thank thanks so okay ok now next yes no hello hi good i we my our the this that it and but first "
              "second third today please unfortunately in because also then finally well what how why if there "
              "you they he she let as on for to".split())
STUB_SKIP = OPENERS - {"it", "that", "this", "there", "to", "for", "on", "as"}   # "Thank you." starts a turn
_COMMON: Optional[set] = None


def _is_common(word: str) -> bool:
    """True for an ordinary dictionary word (so a capital on it is probably the recogniser's)."""
    global _COMMON
    if _COMMON is None:
        try:
            with open("/usr/share/dict/words", "r", encoding="utf-8", errors="ignore") as fh:
                _COMMON = {w.strip() for w in fh if w[:1].islower()}
        except OSError:
            _COMMON = set()
    w = word.lower()
    return w in LOWER_OK or w in _COMMON or (w.endswith("s") and w[:-1] in _COMMON) \
        or (w.endswith("ing") and (w[:-3] in _COMMON or w[:-3] + "e" in _COMMON)) or (w.endswith("ed") and w[:-2] in _COMMON)


def _lower_first(b: str) -> str:
    first = re.match(r"[A-Za-z']+", b)
    if first and first.group(0) != "I" and not first.group(0).startswith("I'") and not first.group(0).isupper() \
            and _is_common(first.group(0)):
        return b[:1].lower() + b[1:]
    return b


def _last_word(text: str) -> str:
    m = re.search(r"([A-Za-z']+)[^A-Za-z']*$", text)
    return m.group(1).lower() if m else ""


def join_pieces(a: str, b: str, continuous: bool = False) -> str:
    """Join two consecutive pieces of one person's speech, undoing the recogniser's
    artificial sentence break and the word it repeats across the cut. `continuous`
    means there was no pause between them, so a full stop at the cut is suspect."""
    a, b = a.rstrip(), b.lstrip()
    if not a:
        return b
    if not b:
        return a
    first = re.match(r"[A-Za-z']+", b)
    lw = _last_word(a)
    if first and lw and first.group(0).lower() == lw and lw not in KEEP_DOUBLE and lw not in ("twenty", "nineteen"):
        kept = re.search(r"([A-Za-z']+)[^A-Za-z']*$", a).group(1)      # "members. / Members reached"
        a = re.sub(r"\s*[A-Za-z']+[^A-Za-z']*$", "", a) if len(a.split()) > 1 else ""
        if a and a[-1] not in ".?!…":
            b = kept + b[len(kept):]                                    # mid-sentence: keep its casing
        return (a.rstrip(",") + " " + b) if a else b
    fw = first.group(0).lower() if first else ""
    if a[-1] == "." and not a.endswith("...") and (lw in NO_END or (continuous and fw not in OPENERS)):
        return a[:-1].rstrip(",") + " " + _lower_first(b)
    if a[-1] not in ".?!…":
        return a + " " + _lower_first(b)
    return a + " " + b


def _split_handover(text: str) -> List[str]:
    """Break a paragraph after "the floor is yours" so the next speaker starts a new one."""
    parts, last = [], 0
    for m in _HANDOVER.finditer(text):
        parts.append(text[last:m.end()].strip())
        last = m.end()
    parts.append(text[last:].strip())
    return [p for p in parts if p]


def prepare(tr: Transcript, glossary: Optional[List[Tuple["re.Pattern[str]", str]]] = None,
            asides: bool = True) -> Transcript:
    """Return a tidied copy of `tr` (see module docstring). The original is not modified."""
    raw = tr.utterances
    echo = mark_echo(raw) if asides else [False] * len(raw)
    n_echo = sum(echo)
    raw = [u for u, e in zip(raw, echo) if not e]
    flags = mark_asides(raw) if asides else [False] * len(raw)
    paras: List[dict] = []
    open_by: Dict[str, dict] = {}          # stream label -> paragraph still being built
    for u, aside in zip(raw, flags):
        label = ASIDE if aside else u.speaker
        if not aside:                       # real speech by someone else ends other people's paragraphs
            for k in [k for k in open_by if k not in (label, ASIDE)]:
                del open_by[k]
        p = open_by.get(label)
        piece = scrub(u.text)
        if not piece:
            continue
        fw = (re.match(r"[A-Za-z']+", piece) or re.match("", "")).group(0).lower()
        words = len(p["text"].split()) if p else 0
        # Silence before this piece: the time since the last one, less the time it took to say.
        silence = (u.seconds - p["last"] - len(u.text.split()) / SPEECH_RATE) if p else 0.0
        ended = p is not None and bool(_SENT_END.search(p["text"])) and _last_word(p["text"]) not in NO_END \
            and (silence >= 0.8 or fw in OPENERS)
        closed = p is not None and bool(_SENT_END.search(p["text"])) and _last_word(p["text"]) not in NO_END
        full = p is not None and (p.get("break") or words >= 2 * PARA_HARD or (closed and words >= PARA_HARD) or (
            ended and (words >= PARA_WORDS or silence >= 3.0 or (silence >= 1.2 and words >= 25))))
        new = p is None or full or u.seconds - p["last"] > JOIN_GAP
        stub = re.match(r"([A-Za-z']+(?:\s[A-Za-z']+)?[.?!])(?:\s+|$)", piece)
        if new and p is not None and stub and stub.group(1).split()[0].lower() not in STUB_SKIP \
                and u.seconds - p["last"] <= JOIN_GAP and silence < 3.0:
            # "Burden. That is a fair point...": the first word or two finish the previous sentence.
            p["text"] = join_pieces(p["text"], stub.group(1), continuous=True)
            p["last"] = u.seconds
            piece = piece[stub.end():]
            if not piece:
                p["break"] = True          # the paragraph ends here; the next piece starts a new one
                continue
        if new:
            p = {"speaker": label, "ts": u.ts, "seconds": u.seconds, "text": "", "last": u.seconds}
            paras.append(p)
            open_by[label] = p
        p["text"] = join_pieces(p["text"], piece, continuous=silence < 0.8)
        p["last"] = u.seconds
    out: List[Utterance] = []
    n_aside = 0
    for p in sorted(paras, key=lambda p: p["seconds"]):
        for part in (_split_handover(p["text"]) if p["speaker"] != ASIDE else [p["text"]]):
            text = numbers(scrub(part))
            if glossary:
                text = apply_glossary(text, glossary)
            if not text or (p["speaker"] == ASIDE and text.strip(" .,!?").lower() in BACKCHANNEL):
                continue
            n_aside += p["speaker"] == ASIDE
            out.append(Utterance(len(out), p["speaker"], p["ts"], p["seconds"], text))
    clean = Transcript(tr.path, tr.meta, tr.title, tr.context, out or list(raw), list(tr.warnings))
    if n_echo:
        mine = any(u.speaker == "You" for u in clean.utterances)
        clean.warnings = [w for w in clean.warnings if not w.startswith("No utterances from 'You'")]
        clean.warnings.append(
            "The microphone picked up what was playing through the speakers (%d passage(s)). Those repeats "
            "were removed so the other side's words are not shown as yours.%s Headphones prevent this." % (
                n_echo, "" if mine else " Nothing else was said into the microphone."))
    if n_aside:
        clean.warnings.append(
            "%d passage(s) of your own speech overlapped the remote audio and were treated as asides "
            "(not said to the meeting); they are shown in the transcript but left out of the notes." % n_aside)
    return clean


def meeting_only(tr: Transcript) -> Transcript:
    """The prepared transcript without asides, re-indexed, for the notes."""
    utts = [Utterance(i, u.speaker, u.ts, u.seconds, u.text)
            for i, u in enumerate(u for u in tr.utterances if u.speaker != ASIDE)]
    return Transcript(tr.path, tr.meta, tr.title, tr.context, utts or tr.utterances, list(tr.warnings))
