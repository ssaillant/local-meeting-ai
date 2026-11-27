#!/usr/bin/python3
"""Play a synthetic two-person "call" through the Mac's speakers so HushScribe's
Call Capture has remote audio to transcribe. Entirely local: uses the built-in
macOS `say` voices and the synthetic transcript shipped with this project.

Usage:  mock_call.py [--minutes N] [--silent-you]

The two remote participants are spoken by two different system voices.
Lines belonging to "You" are shown on screen for you to read aloud into the
microphone (or skipped with --silent-you).
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from meetingai import transcript  # noqa: E402

FIXTURE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "2026-11-18 14-02-11 Call Recording.md"
VOICES = {"Speaker 2": "Daniel", "Speaker 3": "Samantha"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--minutes", type=float, default=4.0, help="stop after about this long (default 4; 0 = whole script, ~15 min)")
    ap.add_argument("--silent-you", action="store_true", help="skip your own lines instead of waiting for you to read them")
    a = ap.parse_args()
    tr = transcript.parse_file(FIXTURE)
    print("Mock call: 2 remote voices (%s). Start HushScribe Call Capture first." % ", ".join(VOICES.values()))
    print("Turn the volume up to a normal listening level. Ctrl-C stops.\n")
    t0 = time.time()
    try:
        for u in tr.utterances:
            if a.minutes and time.time() - t0 > a.minutes * 60:
                break
            if u.speaker == "You":
                if a.silent_you:
                    continue
                print("\033[1mYOUR LINE, read aloud:\033[0m\n  %s\n" % u.text)
                time.sleep(max(4.0, len(u.text.split()) / 2.4))  # time to read it
            else:
                print("[%s speaking]" % u.speaker)
                subprocess.call(["/usr/bin/say", "-v", VOICES[u.speaker], "-r", "185", u.text])
                time.sleep(0.6)
    except KeyboardInterrupt:
        subprocess.call(["/usr/bin/killall", "say"], stderr=subprocess.DEVNULL)
        print("\nStopped.")
    print("\nMock call finished after %d s. Now stop Call Capture in HushScribe, wait for \"Ready\", then run:  lma latest --wait" % (time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
