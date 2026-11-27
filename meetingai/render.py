"""Render the final Markdown notes. The list sections (3-12) are built
directly from verified items, not written by the LLM."""
from __future__ import annotations

from typing import Dict, List

from . import __version__
from .config import Config
from .transcript import Transcript
from .util import now_iso

NONE = "_None recorded in the transcript._"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _flags(it: dict) -> str:
    return "".join("\n  - ⚠ %s" % f for f in it.get("flags", []))


def _item(it: dict, show_reasoning: bool = True) -> str:
    s = "- **[%s %s]** %s%s" % (it["ts"], it["speaker"], "(%s) " % it["who"] if it.get("who") else "",
                                it["statement"])
    if show_reasoning and it.get("reasoning"):
        s += " *Reasoning:* %s" % it["reasoning"]
    label = {"explicit": "explicitly said", "interpretation": "interpretation",
             "inference": "inference", "heuristic": "detected automatically"}[it["basis"]]
    s += "\n  - *%s* · “%s”" % (label, it["quote"])
    return s + _flags(it)


def _section(items: List[dict], types, empty: str = NONE, show_reasoning: bool = True) -> str:
    rows = [_item(i, show_reasoning) for i in items if i["type"] in types]
    return "\n".join(rows) if rows else empty


def render(tr: Transcript, source_name: str, sha: str, original_name: str, model: str, cfg: Config,
           topics: List[dict], items: List[dict], rejected: List[dict], discussion: str,
           summary: str, stats: Dict[str, object], title: str = "") -> str:
    m = tr.meta
    title = title or tr.title or source_name
    L: List[str] = []
    L += ["---", "type: meeting-notes", 'title: "%s"' % title.replace('"', "'"),
          'source_transcript: "%s"' % source_name.replace('"', "'"),
          'source_sha256: "%s"' % sha,
          'untouched_original: "originals/%s"' % original_name.replace('"', "'"),
          'model: "%s"' % model, 'generated: "%s"' % now_iso(),
          'generator: "local-meeting-ai %s"' % __version__,
          "context_tokens: %d" % int(cfg.context_tokens),
          "sections_analysed: %d" % stats["chunks"], "---", "",
          "# Meeting notes — %s" % title, "",
          "> Machine-generated on this Mac by `%s`. These notes are an aid, not a record: "
          "check anything consequential against the transcript." % model, ""]
    facts = []
    if m.get("created"):
        facts.append("**Date:** %s %s" % (m.get("created"), m.get("time", "")))
    if m.get("duration"):
        facts.append("**Duration:** %s" % m.get("duration"))
    if m.get("source_app"):
        facts.append("**Source:** %s" % m.get("source_app"))
    facts.append("**Speaker labels:** %s" % ", ".join(tr.speakers))
    L += [" · ".join(facts), ""]
    if tr.context:
        L += ["**Context entered at recording time:** %s" % tr.context, ""]
    L += ["**Reading the citations.** `[HH:MM:SS Label]` is the clock time and speaker label of "
          "the supporting line in the transcript. “You” is the person who recorded the meeting; "
          "other labels are exactly those in the transcript and are not identified further. "
          "Each listed item is marked *explicitly said*, *interpretation* (a reasonable reading) "
          "or *inference* (an implication nobody stated).", ""]

    L += ["## Transcript integrity", ""]
    if tr.warnings:
        L += ["**This transcript may be incomplete or degraded:**", ""]
        L += ["- ⚠ %s" % w for w in tr.warnings]
    else:
        L += ["No signs of an incomplete transcript were detected (heuristic checks: finalisation, "
              "cut-off ending, long gaps, missing audio stream)."]
    L += ["", "## 1. Executive summary", "", summary.strip(), "",
          "## 2. Detailed substantive discussion", "", discussion.strip(), "",
          "## 3. Main arguments and supporting reasoning", "", _section(items, ("argument",)), "",
          "### Facts, figures and announcements reported", "", _section(items, ("key_point",)), "",
          "## 4. Objections and counterarguments", "", _section(items, ("objection",)), "",
          "## 5. Important qualifications and minority positions", "",
          _section(items, ("qualification", "minority_position")), "",
          "## 6. Explicit decisions and agreements", "",
          _section(items, ("decision",), "_No explicit decisions or agreements were found in the transcript._"), "",
          "## 7. Proposed decisions that were not adopted", "",
          _section(items, ("proposal_not_adopted",)), "",
          "## 8. Action items and responsible parties", ""]
    actions = [i for i in items if i["type"] == "action_item"]
    if actions:
        L += ["| Action | Responsible | Deadline | Evidence |", "|---|---|---|---|"]
        for a in actions:
            L.append("| %s | %s | %s | [%s %s] “%s” |" % (
                _cell(a["statement"]), _cell(a["owner"] or "not stated"),
                _cell(a["due"] or "not stated"), a["ts"], _cell(a["speaker"]), _cell(a["quote"])))
        notes = ["- [%s] ⚠ %s" % (a["ts"], f) for a in actions for f in a.get("flags", [])]
        if notes:
            L += [""] + notes
    else:
        L.append("_No explicitly assigned action items were found in the transcript._")
    L += ["", "## 9. Deadlines", ""]
    dl = [i for i in items if i["due"]]
    if dl:
        for d in dl:
            L.append("- **%s** — %s [%s %s] “%s”" % (d["due"], d["statement"], d["ts"], d["speaker"], d["quote"]))
    else:
        L.append("_No deadlines were actually specified in the transcript._")
    L += ["", "## 10. Unresolved questions", "", _section(items, ("open_question",), show_reasoning=False), "",
          "## 11. Technical terminology and formulations worth retaining", "",
          _section(items, ("terminology",), show_reasoning=False), "",
          "## 12. Uncertain or potentially mistranscribed passages", "",
          _section(items, ("uncertain_passage",), "_None flagged. Speech recognition errors can still be present._"), "",
          "## Verification report", "",
          "- Items proposed by the model: %d" % stats["items_proposed"],
          "- Kept after verbatim-quote check and de-duplication: %d" % stats["items_quote_verified"],
          "- Kept after second-pass check of decisions, actions and deadlines: %d%s" % (
              stats["items_kept"], "" if stats["llm_verify"] else " (second pass disabled)"),
          "- Excluded as unverifiable: %d" % stats["items_rejected"],
          "- Passages flagged by the rule-based check for garbled speech (section 12): %d" % stats["items_auto"],
          "- Citations in sections 1–2: %d valid, %d flagged" % (stats["citations_valid"], stats["citations_invalid"]),
          "- Sections 1–2 are written by the model from verified evidence and can still contain "
          "errors of emphasis or wording; sections 3–12 are assembled directly from verified items.",
          ""]
    if rejected:
        L += ["### Claims the model proposed that were excluded", "",
              "These did not survive verification and are **not** part of the notes above.", ""]
        for r in rejected:
            L.append("- (%s) %s — *%s*" % (r["type"].replace("_", " "), r["statement"], r.get("reason", "unverified")))
        L.append("")
    return "\n".join(L).rstrip() + "\n"


PUBLIC_ITEM_KEYS = ("type", "statement", "reasoning", "basis", "speaker", "ts", "quote", "owner",
                    "due", "flags", "reason", "who")


def sidecar(tr: Transcript, source_name: str, sha: str, original_name: str, model: str, cfg: Config,
            topics: List[dict], items: List[dict], rejected: List[dict], discussion: str,
            summary: str, stats: Dict[str, object], title: str, people: List[dict] = ()) -> dict:
    """The same notes as structured data, for the menu-bar app."""
    def pub(i: dict) -> dict:
        return {k: i[k] for k in PUBLIC_ITEM_KEYS if k in i and i[k] not in ("", [], None)}
    return {
        "schema": 1, "title": title, "source_transcript": source_name, "source_sha256": sha,
        "untouched_original": "originals/" + original_name, "model": model, "generated": now_iso(),
        "generator": "local-meeting-ai " + __version__, "context_tokens": int(cfg.context_tokens),
        "meta": {k: tr.meta.get(k) for k in ("created", "time", "duration", "source_app", "type") if tr.meta.get(k)},
        "speakers": tr.speakers, "integrity_warnings": tr.warnings,
        "summary_md": summary.strip(), "discussion_md": discussion.strip(),
        "topics": [{"title": t["title"], "start": t["start"], "summary": t["summary"]} for t in topics],
        "items": [pub(i) for i in items], "rejected": [pub(i) for i in rejected], "stats": stats,
        # Where a remote speaker was introduced by name (from the words, not from the voice).
        "people": [{"name": p["name"], "ts": p["ts"]} for p in people],
    }
