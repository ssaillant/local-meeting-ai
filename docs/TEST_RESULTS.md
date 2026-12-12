# Test results

Run on 2026-11-20 on the target machine: MacBook Air (Mac17,4), Apple M5,
16 GB, macOS 26.7.3, system Python 3.9.6, Ollama 0.40.16, `qwen3.5:9b`
(7.6 GB, MLX runner). All test data is synthetic; no real meeting content was
used at any point.

## 1. Automated tests: 71 of 71 pass (16 s)

`scripts/run_tests.sh`; full output in `docs/unit-test-output.txt`. These use an
in-process fake Ollama on 127.0.0.1 that deliberately misbehaves (fabricated
decision, invented owner and deadline, wrong speaker label, invalid citation,
malformed JSON, truncated output, mid-job failure).

| Area requested | What is tested | Result |
|---|---|---|
| Transcript detection | Finished / still recording / never finalised / HushScribe summary files / hidden temp files / rewrite in progress; waiting until stable | pass |
| Long-transcript chunking | 600- and 900-utterance transcripts: every utterance covered, in order, overlap present and identical to the previous section's tail, each section within budget; a single 900-sentence utterance is split | pass |
| Timestamp preservation | Every timestamp in the file is parsed unchanged, survives chunking, and every citation in sections 3-12 exists in the transcript; midnight rollover | pass |
| Speaker attribution | Labels kept verbatim (including names already in the transcript); a wrong label from the model is replaced by the transcript's; prose that names one speaker but cites another is flagged | pass |
| Duplicate prevention | Second run makes no model calls; a renamed transcript is recognised by content hash; `--force` and a different model create separate outputs | pass |
| Error handling | Malformed JSON retried; persistent failure recorded as a failed job with no partial notes; retry resumes from saved sections; truncated output triggers section splitting; invalid files do not stop a batch | pass |
| Model unavailability | Missing model gives exit code 5 and the `ollama pull` hint; server down gives exit code 6 | pass |
| Output formatting | All 12 required sections plus integrity and verification report, in order, with frontmatter and model name | pass |
| No invention | Fabricated decision excluded and disclosed in the verification report; invented owner and deadline removed ("not stated"); invalid citation marked in place | pass |
| Offline operation | Non-loopback hosts rejected by config and client; all requests go to 127.0.0.1 even with proxy variables set; a socket-level guard confirms no non-loopback connection during processing; no third-party or network modules in the source | pass |
| Memory constraints | Prompt + output fits the context at 4K/8K/16K/32K; default 16K; managed server limited to one model and one request; model unloaded after a run; summarization refused during capture or when free memory is low | pass |
| Privacy hygiene | Log and job registry contain no transcript words or file names; outputs 0600, originals 0400, folders 0700; original byte-identical and source untouched; retention never deletes without confirmation; synced folder detected | pass |

## 2. End-to-end with the real model: pass

Input: `samples/sample-input-synthetic-transcript.md` (42 utterances, 3 speaker
labels, 16 minutes, about 2,300 words, written to include a disagreement, a
qualified agreement, a parked question, a rejected proposal, a minority
position, three action items with two dated deadlines, and one garbled line).

Command: `lma latest` in a throwaway data folder. Output:
`samples/sample-output-synthetic-meeting.notes.qwen3.5-9b.md`.

| Measure | Result |
|---|---|
| Wall time | 284 s (four runs during development: 255, 264, 255, 284 s) |
| Sections analysed | 2 (93 s and 60 s) |
| Items proposed by the model / kept | 30 / 30, plus 1 rule-based flag |
| Decisions in section 6 | 4, all correct and explicitly agreed in the transcript |
| Action items | 3 of 3 found, owners correct, deadlines "next Wednesday", "the twenty seventh", "before the next meeting" all verbatim |
| Garbled line (14:17:41) | Flagged in section 12 by the rule-based check |
| Citations in model prose | 65 valid, 7 flagged in place (wrong speaker for the cited time) |
| Second run | Skipped as already processed, no model call |
| Server lifecycle | Started on demand, sandboxed, stopped afterwards; model unloaded |

Generation speed about 36 tokens/s. Model memory about 8.5 GB. With other
applications open (a virtual machine, a browser), free memory fell to 21% and
swap use was high during the first run; it still completed.

### Defects found by the real-model run and fixed

- The first run failed: the model's analysis of one large section exceeded the
  output limit and the JSON was cut off. The job was correctly recorded as
  failed with no partial notes. Fix: smaller sections (2,200 tokens), tighter
  quote length, and automatic halving of any section whose output is truncated.
- A garbled line was not flagged by the model: added a rule-based check.
- Prose attributed a point to the wrong speaker while citing a valid line:
  added a check that flags a sentence naming one speaker but citing another.

### Weaknesses that remain (model quality, not plumbing)

- **Section 7 over-includes.** In the sample it lists Speaker 3's hybrid
  proposal as "not adopted" although the group adopted it six minutes later
  (correctly recorded in section 6). The second-pass check reduces this but did
  not catch it here.
- **Run-to-run variation.** Across four runs the parked burden-of-proof
  question appeared in section 6 in three and only in sections 1-2 in one.
  Item counts varied from 30 to 35.
- **Prose errors in sections 1-2.** Seven citations were flagged for speaker
  mismatch in the sample. Flagging depends on the sentence naming exactly one
  speaker; other misattributions can pass unflagged.
- **Paraphrase drift is not checked.** A statement can have a genuine quote and
  still overstate it. The quote is printed next to each item for that reason.

## 3. Local-only verification on the live system: pass

- `lma verify`: 0 failures, 0 warnings (output reproduced in the delivery report).
- Server started by `lma`: listening on `127.0.0.1:11434` only (`lsof`);
  environment shows `OLLAMA_NO_CLOUD=1`, `OLLAMA_DEBUG=0`,
  `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_CONTEXT_LENGTH=16384`.
- Sandbox: under the same profile, `curl https://ollama.com` and
  `curl http://1.1.1.1` failed while `curl http://127.0.0.1:11434` worked. A
  model pull requested through the sandboxed server failed with
  `connect: operation not permitted`. The complete end-to-end runs above were
  performed with the server in this sandbox, so **inference demonstrably works
  with the model server cut off from every external network.**

## 4. Offline test with the network physically disconnected: pass

Run by the owner on 2026-11-20 with Wi-Fi off (`scripts/offline_test.sh`). The
script confirmed the internet was unreachable, then processed the synthetic
meeting with `qwen3.5:9b`: 2 sections, 22 items kept, 1 citation flagged,
complete notes in 216 s. Result: PASS.

## 5. Found during first real use

- A recording made in HushScribe's Voice Memo mode goes to `voice-memos/`, not
  `transcripts/`; `lma latest` now says so and prints the command to process it.
- HushScribe's Transcript Viewer "Export to Markdown" uses a different layout
  (no frontmatter, times in backticks). The parser now accepts it; notes from
  such a file carry a warning that date and duration are unknown.
- Voice Memo mode leaves the temporary system-audio WAV behind (two files were
  found after two memo attempts). See `docs/PRIVACY_CHECKLIST.md`.

## 6. First live capture through HushScribe: works, with two limitations

Run by the owner on 2026-11-20 using `scripts/mock_call.py` (the synthetic
script spoken by two macOS voices through the laptop speakers) while HushScribe
3.5.0 ran Call Capture.

- A first attempt captured the microphone only (all lines "You", no system
  audio buffer). After the Screen Recording permission was checked and
  HushScribe relaunched, system audio was captured.
- Second attempt (2 min 55 s): HushScribe wrote and finalised a transcript in
  the documented format; `lma` detected it as complete, parsed 47 utterances
  with no integrity warnings, and produced notes in 95 s (12 items kept, 2
  excluded, 2 citations flagged). This confirms the parser against a file
  produced by the app itself.
- **Limitation: speaker separation merged the two synthetic voices** into one
  label, "Speaker 2". Not yet tested with real voices.
- **Limitation: microphone echo.** With laptop speakers, 22 of 24 "You" lines
  duplicated a remote line; the owner was silent throughout. Headphones are
  needed for usable attribution.
- Quitting HushScribe during a recording leaves the transcript unfinalised
  (handled: flagged as possibly incomplete, skipped by `lma all`).

## 7. No-audio HushScribe build (2026-11-20)

- Built from source commit `51103f0` with `vendor/hushscribe-local-meeting-ai.patch` (as it then was)
  using the command-line tools only (240 s); the precompiled `mlx.metallib`
  was reused from the notarised app.
- The string `hushscribe_sys_audio` is present in the stock binary and absent
  from the patched one; `lma verify` reports "patched no-audio build".
- **Capture with the patched app: pass.** After the Screen Recording permission
  was reset and granted afresh, a 2 min 42 s Call Capture of the mock call
  produced 24 system-audio lines ("Speaker 2") and 24 microphone lines, and was
  finalised normally. Checked during the recording and again afterwards: no
  audio file of any name in the temp folders and none open by HushScribe. With
  the stock app a growing WAV was present at the same point.
- Getting the permission to apply took two fixes, both now built into the
  process: only one copy of the app may exist on disk (extra bundles with the
  same identifier caused macOS to decline capture), and the old grant must be
  cleared with `tccutil reset ScreenCapture com.drcursor.hushscribe` before
  HushScribe is reopened and the prompt accepted.

## 8. Meeting Notes app (2026-11-20)

- Engine additions covered by 8 new automated tests: meeting titles, renaming
  of generically named transcripts (content unchanged, user-named files kept),
  structured notes file matching the Markdown, title reuse across models,
  grouped citations checked one by one, the JSON commands the app calls, and
  interrupted runs not being shown as running.
- Real model: named the synthetic meeting "Hybrid Risk Thresholds and Burden of
  Proof" and the live test recording "Hybrid Thresholds and Ratchet Problem";
  the transcript and notes files were renamed accordingly.
- The app builds with the command-line tools, installs and launches. Its views
  were checked by rendering them to images from synthetic demo data
  (`app/snapshots/`): menu panel, meeting list, Summary, Analysis, Transcript,
  light and dark.
- **Not verified by me:** the live window itself (clicking, scrolling, the
  jump from a reference to the transcript, the progress screen while notes are
  written). I cannot see or operate the screen; these need the owner's eyes.

## 9. Merged app: Meeting Notes inside HushScribe (2026-11-20)

- The notes interface became a library (`app/MeetingNotes`, MeetingNotesKit)
  linked into the patched HushScribe; the separate Meeting Notes app and its
  login item were removed. HushScribe itself is now the login item.
- Layout follows the owner's reference: sidebar (Home, Meetings, Settings),
  Home with a recording banner, a ready-for-notes card, Today/Past list and a
  models card. No features were added beyond those already built.
- Builds with the command-line tools; the merged binary still contains no
  system-audio buffer code (`lma verify`: patched no-audio build).
- The merged app launches and its Meeting Notes window (1180 x 760) appears on
  screen. Views were checked as rendered images from synthetic demo data.
- **Not verified by me:** operating the live window, and recording from the
  Home banner. Screen Recording must be granted again for this build before
  remote audio is captured.

## 10. Later additions (2026-11-20)

- Recording state: the list follows the recorder, so an abandoned file shows
  as Interrupted (or Empty when nothing was transcribed) at once. Tested for the
  engine side; the window behaviour is unverified by me.
- Rename, delete (to Trash) and speaker display names: engine commands covered
  by 3 new tests (files renamed and still linked; all files of a meeting listed
  and records cleared; names applied on display only, transcript bytes
  unchanged). The window's dialogs are unverified by me.
- Ministral 3 8B downloaded and run on the 10:14 mock-call recording: notes in
  152 s, 14 points kept, 1 rejected, no citations flagged (Qwen3.5 9B on the
  same recording: 70 s, 8 kept, 1 rejected, 3 flagged). One run each, so this
  is not a comparison of quality. Note: this run went through the Ollama desktop
  app's own server, which had been started by accident, not through the
  sandboxed server.

## 11. Not tested

| Item | Why | How to do it |
|---|---|---|
| HushScribe network behaviour at runtime | Source was read; the binary was not monitored. | Outbound firewall, see `docs/PRIVACY_CHECKLIST.md` |
| A real call with several human speakers, and with headphones | Only the two-voice mock call through speakers, and voice separation on computer voices, so far. | Record a real call wearing a headset |
| Long real meetings (60 minutes or more) | Only a 900-utterance synthetic transcript with the fake model, and the 16-minute one with the real model. Timing for an hour is an extrapolation. | Process a long transcript and check `lma status` |
| WhisperKit Large v3 | Optional download inside HushScribe. | HushScribe → Settings → Models |
| Non-English meetings | Prompts are in English; Parakeet v3 covers 25 European languages. Untested. | Try one and review |

## 2026-11-20: clean-up, asides, names, agenda summary

- 75 unit tests pass (`scripts/run_tests.sh`), including four for the clean-up step.
- Real-model run (qwen3.5:9b) on `tests/synthetic_plenary.py`, a synthetic plenary written with
  the recorder's defects: 57 pieces became 10 paragraphs, the overlapping aside was separated,
  three introductions were verified, title "Harbour Data Forum - fourth online meeting",
  17 items kept, 1 excluded, 0 citations flagged, 139 s.
- Not verified: the recorder change on live audio (needs a call or `scripts/mock_call.py`).

## 2026-11-28: telling remote voices apart

- The other side's sound is held in memory during a capture (16 kHz, about 115 MB per hour,
  up to four hours) and discarded when it ends; it is never written to disk. At the end the
  voices are grouped with FluidAudio's offline diarizer and the transcript's "Them" lines
  become "Speaker 2", "Speaker 3", ... A piece in which the speaker changes is split at the
  nearest pause, using the recogniser's word times.
- Tested with `HushScribe --voices-selftest <file>` on synthetic meetings made with the Mac's
  computer voices (no real audio): four voices, 109 s: four voices found, 87% of speaking time
  on the right person; six voices, 332 s: six found, 90%; one voice: left as "Them".
  Grouping took 2 s for the 332 s file.
- The library's default sensitivity (0.6) put all voices in one or two groups; 0.8 is used
  (`defaults write com.drcursor.hushscribe lmaVoiceThreshold <0.5–0.95>` changes it).
- Errors seen: turns shorter than about 3 s go to a neighbouring speaker; one 5 s turn was
  given to the wrong voice.
- Not verified: real human voices on a real call (computer voices are steadier than people),
  call-app audio compression, people talking over each other, and memory use on a call
  longer than an hour. 79 unit tests pass.

## 2026-12-02: timing (talk rehearsals)

- New Timing tab: length, speaking time, words and pace; for a capture in which one voice has
  85% or more of the speaking time, the length and pace of each part between silences of 4 s
  or more, the longest pauses, and how far over or under a typed slot the run was; for
  meetings, time, share and pace per speaker. Computed from the transcript's clock times
  (`meetingai/timing.py`); no audio is involved and no model is needed.
- 82 unit tests pass, three of them for timing: a synthetic three-part talk at 150 words a
  minute is measured within 4 s per part and 10% on pace.
- Not verified: a real rehearsal. Clock times are to the second and mark the end of each
  transcribed piece, so parts and pauses are estimates good to a few seconds.

## 2026-12-12: names offered for numbered voices

- `library.suggest_names`: one unit test on made-up labels and names (offered when a voice was
  introduced under one name only; not for "Them", not when two names fall on one voice, not when
  one name falls on two voices, not when the user already named the label or used the name).
- 83 tests pass. The app builds and is installed. The badge and naming box were not looked at on
  screen, and no real or synthetic call with introductions was run through it end to end.

## 2026-12-12: exact timings and the index of subjects

**Exact timings.**
- Recorder: a synthetic sound file (two computer voices, three passages with known silences) was
  fed through the capture path at live speed (`LMA_REALTIME=1 HushScribe --voices-selftest`).
  Written starts were within 0.07 s of the true ones (2.02 / 15.84 / 32.82 s against 2.00 / 15.77 /
  32.82 s) and lengths within 0.2 s (8.64 / 8.82 / 8.34 s against 8.74 / 9.01 / 8.45 s).
- A first version took the times from the recogniser's word times: starts 0.2 s early, lengths
  0.6 to 0.9 s long. Replaced by measuring loudness inside each piece.
- Notes side: two unit tests (exact times are used as written; a transcript with any line
  lacking them falls back to estimates).
- Not done: a live capture with a microphone and a real call. Background noise louder than a
  twelfth of the speech makes the recorder fall back to the whole piece, which is up to about a
  second longer than the speech.

**Index of subjects.**
- Three unit tests with the stand-in model: only verified points appear, a speaker label and an
  over-long phrase are refused as headings, files are owner-only, a second run calls no model,
  deleted notes leave the index, and notes made from the command line are filed by themselves.
- Real local model (qwen3.5:9b) on three made-up meetings in a throwaway folder: 12 s for all
  three; it produced six headings, four of them shared by two or three meetings, with the pier,
  ferry and fuel topics of different meetings filed together. One filing was debatable
  (complaints about ferry times also under "Budget").
- The Subjects page was rendered off screen from that index; the search field and links cannot
  be drawn that way and were not exercised. Not run on real meetings: 31 are waiting to be filed.
- 88 tests pass.

## 2026-12-12 (later): stricter filing in the index of subjects

- First filing of the user's 31 real meetings gave 321 headings, 131 of them shared by two or
  more meetings (counts only; the headings were not read during development). Too many to browse.
- Changes: one heading per topic (two at most), four words at most, plurals merged, a broader
  instruction to reuse, a two-round rebuild, and one-meeting headings hidden unless asked for.
- The three made-up meetings, rebuilt with the real model: 3 headings instead of 6, all shared
  (Budget 3, Ferry timetable 2, Pier repairs 2); 17 s for both rounds.
- 89 tests pass (one new: the rebuild runs twice and offers only shared headings at the start of
  the second round). The tick box was not exercised on screen.

