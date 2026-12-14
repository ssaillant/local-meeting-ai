# Local Meeting AI

Meeting notes made entirely on one Mac. A patched open-source recorder transcribes both sides of
a call on the device, a local model writes the notes, and code checks every point against the
transcript before it is kept. No audio is saved, and no cloud service sees meeting content.

<img src="app/snapshots/3-summary.png" width="620" alt="Summary of a synthetic meeting: an overview with references to the transcript, then decisions, action items and open questions, each with the quote it rests on">

*A synthetic test meeting. Every blue reference opens the transcript at that line.*

## What it does

- **Transcribes on the device** with NVIDIA Parakeet (English or multilingual), microphone and
  call audio as two separate streams. Audio is held in memory and discarded; it is never written
  to disk.
- **Writes notes with a local model** (Qwen3.5 9B through Ollama): a summary, notes in a fixed
  filing template (meeting or interview), and an analysis of positions and disagreements.
- **Checks what the model says.** Each decision, action item and deadline must come with a
  verbatim quote; code looks the quote up in the transcript and drops what it cannot find. What
  was dropped is listed at the bottom of the notes.
- **Tells remote voices apart** after the call, from sound kept in memory only, and offers a
  name where someone was introduced in the transcript. Nothing is named without your say.
- **Indexes subjects across meetings:** what every meeting said about the same subject, with
  links back to the lines.
- **Times talks and meetings:** length, pace, each part of a rehearsal against its slot, and how
  long each person spoke.
- **Enforces "local only" in code:** the notes engine refuses any non-loopback address and runs
  the model server in a sandbox with no external network. `lma verify` reports on it.

## Status: what is proven and what is not

A personal project, in regular use by its author on one Mac (Apple Silicon, 16 GB, macOS 26). It is
not packaged: you build the recorder from source. It has 89 automated tests on synthetic
transcripts, and `docs/TEST_RESULTS.md` records every measurement, including the ones that went
badly.

| | |
|---|---|
| Works and is tested | Transcription at pauses, quote-checked notes, renaming, queueing, retention, local-only enforcement, the subject index, timing |
| Tested on computer voices only | Telling remote voices apart (87 to 90% of words on synthetic calls of 4 and 6 voices) |
| Built, not yet tried on a live call | Echo cancelling, exact timings with a real microphone, name suggestions |
| Known limits | A 9B model sometimes misattributes a point or calls a position a decision in its prose; very short turns are often given to the wrong voice; one meeting is processed at a time |
| Not addressed | Windows or Intel Macs, several users, a shared library, consent management |

Recording other people has legal and ethical conditions that software does not settle. The
templates in `templates/` (participant notice, confidentiality checklist, legitimate-interest
assessment) are starting points, not legal advice, and using them does not establish compliance.

Where to read more: `docs/FINDINGS.md` (what was learned, useful to anyone building something
similar), `docs/TEST_RESULTS.md` (what was measured), `docs/PRIVACY_CHECKLIST.md` (what is
enforced, what remains on disk, what is unverified), `docs/ENHANCEMENTS.md` (what is not built).

## How it works

```
HushScribe, patched (on-device speech recognition; no audio written to disk)
   └─ writes  ~/LocalMeetingAI/transcripts/<date> Call Recording.md
lma (this project, Python standard library only)
   ├─ waits until the transcript is finished, keeps a read-only original
   ├─ tidies it for reading (the file itself is never changed)
   ├─ splits it into overlapping chronological sections
   ├─ local model extracts evidence per section (JSON, with verbatim quotes)
   ├─ code checks every quote against the transcript, drops what it cannot find
   ├─ local model double-checks decisions, action items and deadlines
   ├─ local model writes summary, notes and analysis from verified evidence only
   └─ writes  ~/LocalMeetingAI/notes/<same name>.notes.<model>.md
Meeting Notes window (SwiftUI, built into the recorder app) shows all of it
```

The recorder is [HushScribe](https://github.com/drcursor/HushScribe) by its authors (MIT). This
project adds a patch to it (`vendor/README.md` lists each change) and is not affiliated with or
endorsed by them.

## The app

Recording and notes are one app: HushScribe built from source with the Meeting Notes window
added. All analysis is done by `lma` on the same Mac.

- **Home.** Start, pause and stop a capture; choose the speech model; a "ready for notes" card;
  recent meetings; the two models in use.
- **Meetings.** Each meeting has five tabs:
  - **Summary:** an opening line, then bullets per agenda item, each with a reference.
  - **Notes:** a fixed filing template. Meeting: Discussed / Decided / Actions. Interview: What
    they think / What they gave me that I didn't have / What to follow up / Who they pointed me to.
  - **Analysis:** what was at stake, positions, agreement and disagreement, what was left open,
    and at most four passages marked "Interpretation".
  - **Transcript:** by speaker and time, with search. Your own speech that overlaps the call
    (talking to someone in the room, loudspeaker echo) is greyed as an aside and left out of
    the notes.
  - **Timing:** length, pace and speaking time; for a talk, each part between pauses.
- **Subjects.** Headings shared by several meetings, and under each what every meeting said.
- **Glossary.** `heard = meant` corrections for terms the recogniser gets wrong.
- **Sidebar options.** Cancel speaker echo, tell remote voices apart, stop after a minute of
  silence, remove empty captures, start at login.

Other things the window does: rename a meeting (files are renamed to match, content is never
changed), move a meeting and its notes to the Trash, name a speaker for one meeting, redo notes
or add a second set from another model, rewrite only the summary, notes or analysis, queue
requests (one model runs at a time), and copy or export as Markdown.

More screens, all rendered from synthetic data, are in `app/snapshots/`. They are drawn without
a screen, so buttons, text fields and tick boxes show as yellow placeholders.

### Capture

Start a capture before the call and stop it after. Automatic capture when a call app starts
using the microphone is an option, off by default; when it is on, Home says so.

**Telling remote voices apart.** With the option on (the default), the other side's sound is
held in memory during a capture and discarded when it ends. When the capture stops, the voices
are grouped and the transcript's "Them" lines become "Speaker 2", "Speaker 3" and so on. Memory:
about 115 MB per hour of call, up to four hours.

**Names.** Where a remote speaker is introduced ("I am X from Y"), the transcript shows
"X, Y · as introduced" at that point, taken from the words and checked against them. Where a
numbered voice was introduced under one name only, that name is offered next to its badge;
nothing is applied until you save it.

**Timing a talk rehearsal.** Capture yourself giving the talk, then open the Timing tab: total
length, pace, the length of each part between pauses of four seconds or more, and how far over
or under your slot you were. The recorder writes, hidden in each transcript line, when the
speech began and how long it lasted (`<!--t 12.34 8.60-->`), measured from the loudness of the
sound before it is discarded. Transcripts made before 2026-12-12 only have a clock time per
line; their figures are estimates and the tab says so.

### Subjects across meetings

The Subjects page and `~/LocalMeetingAI/index/syntopicon.md` list, under each subject heading,
what every meeting said about it: the topics filed there and their verified points, each with
the time it was said.

- **What the model does.** One small job per meeting: it files each topic under one broad heading
  (two at most) and is told to reuse an existing heading even where the fit is loose. It sees
  topic titles, summaries and a few verified points, never the transcript. Headings that are a
  speaker label, the meeting's own title or longer than four words are refused, and headings
  that differ only in case, punctuation or a plural "s" count as one.
- **One-meeting headings.** The page shows the headings that several meetings share. A tick box
  shows the rest, and searching always looks through all of them. In the file they come last,
  under "In one meeting only".
- **What it does not do.** Nothing under a heading is written by the model here. It is copied
  from the notes that already passed verification, so the index cannot contain a point the notes
  do not.
- **When.** New notes are filed as soon as they are written (`"index_subjects": false` in the
  config turns that off). Meetings that already had notes are filed with the button on the
  Subjects page or `lma index`; it takes a few seconds per meeting.
- **Deleting.** The index is rebuilt from the notes that exist. A meeting moved to the Trash, or
  removed by `lma retention`, leaves the index.
- **Limits.** The headings are a model's judgement: a topic can be filed under a heading you
  would not choose, and broad headings can lump together things you would keep apart.
  `lma index --rebuild` files everything twice: the second round offers only the headings that
  several meetings shared in the first, which folds one-off headings into shared ones. It
  takes under a minute per meeting.

## Command line

Everything the app does goes through `lma`, which can also be used alone:

```bash
lma latest --wait     # notes for the most recent capture
lma notes 1           # read them
```

`lma` with no arguments shows a menu.

| Task | Command |
|---|---|
| Process latest meeting | `lma latest` (add `--wait` to wait for HushScribe to finish) |
| Process a selected transcript | `lma process "<file, name, or part of the name>"` |
| Process all unprocessed transcripts (also retries failed ones) | `lma all` |
| View meeting notes | `lma notes` lists; `lma notes 1` shows the newest; `--open` opens in an editor |
| Reprocess using a different LLM | `lma reprocess latest --model ministral-3:8b` |
| Write one part again from the verified points | `lma rewrite <transcript> --part summary\|notes\|analysis` |
| Check model availability | `lma models` |
| Verify local-only configuration | `lma verify` |
| Inspect current processing status | `lma status` |
| Process transcripts as they finish (foreground, Ctrl-C stops) | `lma watch` |
| File meetings under subjects and write the index across meetings | `lma index` (`--rebuild` files everything again) |
| Review leftover HushScribe temp audio and session records | `lma cleanup-temp` |
| Review files past the retention period | `lma retention --days 180` |
| Show configuration | `lma config` |

## What the notes contain

Every notes file has, in this order: a transcript-integrity check, then

1. Executive summary
2. Detailed substantive discussion
3. Main arguments and supporting reasoning
4. Objections and counterarguments
5. Important qualifications and minority positions
6. Explicit decisions and agreements
7. Proposed decisions that were not adopted
8. Action items and responsible parties
9. Deadlines (only where actually specified)
10. Unresolved questions
11. Technical terminology and formulations worth retaining
12. Uncertain or potentially mistranscribed passages

and a verification report.

How to read them:

- `[14:05:21 Speaker 2]` is the clock time and speaker label of the supporting
  line in the transcript. Labels are copied from the transcript. A name appears
  only where you typed one for that meeting, and then only on display: the
  transcript and notes files keep the label.
- Each item in sections 3-12 is marked *explicitly said*, *interpretation* or
  *inference*, and shows the transcript words it rests on.
- **Sections 3-12 are assembled by code from items whose quotes were found in
  the transcript.** A decision, action item or deadline the model proposes
  without a matching quote is excluded and listed at the bottom under "Claims
  the model proposed that were excluded".
- **Sections 1-2 are prose written by the model** from that verified evidence.
  Their citations are checked; one that does not match the transcript is marked
  `⚠` in place. The wording can still over- or under-state things.
- "Transcript integrity" warns when the transcript looks incomplete: never
  finalised, cut off mid-sentence, long silent gaps, or one audio stream missing.

The notes are an aid. For anything consequential, read the cited lines in the
transcript.

**How long it takes.** On a MacBook Air (M5, 16 GB) Qwen3.5 9B generates
about 36 tokens per second. The 16-minute synthetic test meeting (2,300 words)
took 4 to 4.5 minutes. Expect roughly a quarter to a third of the meeting's
length for dense discussion; a one-hour meeting should take 15 to 20 minutes
(extrapolated, not yet measured on a real long transcript). Close
memory-hungry applications first: the model needs about 8.5 GB.

**Known limits of a 9B model** (seen in testing, see `docs/TEST_RESULTS.md`):
results vary from run to run; section 7 sometimes lists a proposal that was in
fact adopted later in the meeting; the prose in sections 1-2 occasionally
attributes a point to the wrong speaker (flagged when detectable) or calls a
position a "decision". Section 6 and the action table have been reliable
because they require a verbatim quote and a second check.

## How "local only" is enforced

- The client refuses any host other than 127.0.0.1 / localhost / ::1 and ignores
  system proxies.
- When Ollama is not already running, `lma` starts `ollama serve` itself bound to
  `127.0.0.1`, with `OLLAMA_NO_CLOUD=1`, debug logging off and its output
  discarded, **inside a macOS sandbox that blocks all non-loopback network
  traffic**, and stops it when the run ends.
- One model in memory, one request at a time, 16K context; the model is
  unloaded after each run. `lma` will not start while HushScribe is capturing
  or still writing a transcript, so transcription and summarization never
  compete for memory.
- **Quit the Ollama menu-bar app before using `lma`** (or do not open it). If the
  app's own server is already running, `lma` uses it, without the sandbox and
  with whatever cloud settings the app has. `lma verify` warns when that is the
  case.

Run `lma verify` for the full report, and see `docs/PRIVACY_CHECKLIST.md` for
what was verified, residual storage (temporary audio, swap, caches) and what
remains unverified.

### Offline verification

Automated (no network or model needed): `scripts/run_tests.sh`.

With the real model and the network physically off: turn Wi-Fi off, then

```bash
scripts/offline_test.sh
```

It confirms the Mac is offline, processes the bundled synthetic meeting in a
temporary folder, reports PASS or FAIL, and removes the folder.

## Folders

```
~/LocalMeetingAI/            owner-only, not synced, excluded from Time Machine and Spotlight
├── transcripts/             written by HushScribe; never modified by lma
├── voice-memos/             HushScribe voice memos (not processed)
├── notes/                   <transcript name>.notes.<model>.md
├── originals/               read-only byte-identical copy of each processed transcript
├── index/                   syntopicon.md and .json: subjects across meetings, rebuilt from the notes
├── state/                   jobs.json (what was processed) and work/ (resumable intermediate analyses)
├── logs/lma.log             hashes, counts and timings only; no content, no file names
└── config/                  config.json and your copies of the privacy templates

this repository              code, tests, synthetic samples; contains no meeting data
```

## Configuration

Edit `~/LocalMeetingAI/config/config.json`. Main settings:

| Key | Default | Meaning |
|---|---|---|
| `model` | `qwen3.5:9b` | Primary LLM |
| `benchmark_model` | `ministral-3:8b` | Second model for comparison (downloaded 2026-11-20). Choose it from the arrow next to Redo notes |
| `context_tokens` | `16384` | Context window. Try `8192` if memory is tight, `32768` for very long meetings. One-off: `lma --context 8192 latest` |
| `chunk_tokens` / `chunk_overlap_tokens` | `2200` / `350` | Section size and overlap. Sections are reduced automatically to fit the context, and a dense section whose analysis overflows the output limit is split in two and retried |
| `max_output_tokens` | `5000` | Output limit per model call |
| `think` | `false` | Model "thinking" mode. `true` is slower and may improve hard cases |
| `llm_verify` | `true` | Second-pass check of decisions, actions and deadlines |
| `settle_seconds` | `20` | How long a transcript must be unchanged before it counts as finished |
| `manage_server` | `true` | Start Ollama when needed and stop it afterwards |
| `sandbox_server` | `true` | Run that server in a sandbox with no external network access |
| `min_free_memory_percent` | `15` | Refuse to load the model below this much free memory |
| `retention_days` | `null` | `null` keeps everything. A number makes `lma retention` list older files; deletion always asks |
| `ollama_host` | `127.0.0.1` | Only loopback addresses are accepted |
| `rename_transcripts` | `true` | Name each meeting and rename the recorder's generically named file to match. Content is never changed |
| `index_subjects` | `true` | File each meeting in the index of subjects when its notes are written |
| `summary_model` / `analysis_model` | main model | A different writer for one part of the notes |

## Setup

Needs an Apple Silicon Mac with 16 GB of memory, the Xcode command-line tools, and
[Ollama](https://ollama.com). Python is the macOS system Python 3.9; there are no third-party
packages.

1. **Recorder.** Install HushScribe 3.5.0 from its release once (the build reuses its icon and
   a precompiled file), then build and install the patched app:
   `scripts/build_hushscribe_noaudio.sh --install`. The script clones the source, applies
   `vendor/hushscribe-local-meeting-ai.patch`, builds in the Meeting Notes window from
   `app/MeetingNotes`, and refuses to build if the code that writes call audio to a file is
   still present.
2. **Signing.** Builds are signed with a self-made certificate, "Local Meeting AI Signing", kept
   in its own keychain, so the signature is the same on every rebuild and macOS keeps the
   Microphone and Screen Recording permissions. Without that keychain the script falls back to
   ad-hoc signing, and Screen Recording must be reset
   (`tccutil reset ScreenCapture com.drcursor.hushscribe`) and granted again after each rebuild.
3. **Model.** `ollama pull qwen3.5:9b` (7.6 GB). Quit the Ollama menu-bar app afterwards; `lma`
   starts its own sandboxed server.
4. **This project.** `scripts/install.sh` creates the data folders with owner-only permissions,
   excludes them from Time Machine and Spotlight, writes a default config, copies the templates
   and links `lma` into `~/.local/bin`. It needs no sudo and overwrites nothing.
5. **First run.** Open HushScribe, accept its disclaimer, grant Microphone and Screen Recording
   (the second is how macOS lets it hear the other participants), and let it download the speech
   model (about 600 MB). Make a short test capture, then run `lma latest --wait` and `lma verify`.

HushScribe limitations that affect transcripts (from its documentation): speaker separation is
imperfect, especially with laptop speakers rather than a headset, and macOS re-asks for Screen
Recording permission about monthly.

## Troubleshooting

| Message | Meaning and fix |
|---|---|
| `transcript is not finished yet` | HushScribe is still recording or identifying speakers. Use `lma latest --wait`. |
| `never finalised by HushScribe` | The recording was interrupted. `lma process "<name>"` still works; the notes will carry an incompleteness warning. |
| `Model unavailable … ollama pull X` | Download the model (needs network once). If `lma`'s sandboxed server is running, stop it first; it cannot download. |
| `only N% of memory is free` | Close applications, or `--force`, or lower `context_tokens`. |
| `another lma run is already processing` | One run at a time; wait for it. |
| A job failed midway | Run the same command again. Finished sections are reused. |
| `lma verify` warns about cloud features | The Ollama app's server is running. Quit the app; `lma` starts its own. |

## Tests

```bash
scripts/run_tests.sh
```

89 automated tests on synthetic transcripts, with a stand-in for the model that misbehaves on
purpose (invented decisions, wrong citations). They cover transcript detection and completion,
chunking, timestamps and speaker labels, duplicate prevention, retries, model and server
failures, output format, loopback-only operation, memory limits, log hygiene, permissions,
retention, timing and the subject index. The last run is in `docs/unit-test-output.txt`; runs
with the real model are in `docs/TEST_RESULTS.md`; a full sample is in `samples/`.

No real meeting was used in development: the fixtures, samples and screenshots are synthetic.

## Licences and versions

| Component | Version | Licence |
|---|---|---|
| HushScribe | 3.5.0 | MIT |
| Parakeet-TDT v2 / v3 (via FluidAudio) | downloaded by HushScribe | CC-BY-4.0 (model), Apache 2.0 (FluidAudio) per their publishers; not re-verified here |
| Ollama | 0.40.16 | MIT |
| Qwen3.5 9B (`qwen3.5:9b`) | digest `d63f830f28d5` | Apache 2.0 |
| Ministral 3 8B (`ministral-3:8b`, optional comparison model) | digest `1922accd5827` | Apache 2.0 per its Ollama page |
| This project | 1.0.0 | MIT (see `LICENSE`) |
