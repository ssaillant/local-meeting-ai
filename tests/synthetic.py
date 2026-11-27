"""Generators for synthetic transcripts in HushScribe's format. No real meeting data."""
import os
import time
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixtures" / "2026-11-18 14-02-11 Call Recording.md"

HEADER = """---
type: meeting
created: "2026-11-19"
time: "{hhmm}"
duration: "{duration}"
source_app: "Zoom"
source_file: "x.md"
attendees: []
context: ""
tags:
  - log/meeting
  - source/hushscribe
---

# Call Recording — 2026-11-19 {hhmm}

**Duration:** {duration} | **Speakers:** 3

---

## Context



---

## Transcript

"""

SENTENCES = [
    "The synthetic proposal number {n} concerns calibration of indicator {n} against the reference set.",
    "I would qualify that, because sample {n} was drawn from a narrower population than the others.",
    "My objection to item {n} is that the estimate depends on an unverified assumption about scale.",
    "Let us record that question {n} about the measurement interval remains open for now.",
]


def fmt(seconds):
    seconds %= 86400
    return "%02d:%02d:%02d" % (seconds // 3600, (seconds % 3600) // 60, seconds % 60)


def make(n_utterances=40, start=10 * 3600, step=20, duration="15:00", speakers=("You", "Speaker 2", "Speaker 3"),
         words_per=1):
    body = HEADER.format(hhmm=fmt(start)[:5], duration=duration)
    for i in range(n_utterances):
        text = " ".join(SENTENCES[(i + k) % len(SENTENCES)].format(n=i * 10 + k) for k in range(words_per))
        body += "**%s** (%s)\n%s\n\n" % (speakers[i % len(speakers)], fmt(start + i * step), text)
    return body


def write(path, text, age=3600):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    t = time.time() - age
    os.utime(path, (t, t))
    return path
