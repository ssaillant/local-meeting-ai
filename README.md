# Local Meeting AI

Detailed, citation-checked meeting notes from HushScribe transcripts, produced
entirely on this Mac by a local Ollama model. No audio is kept, no cloud
service sees meeting content, and every original transcript is preserved for
verification.

```
HushScribe (on-device speech recognition)
   └─ writes  ~/LocalMeetingAI/transcripts/<date> Call Recording.md
lma (this project, Python standard library only)
   ├─ waits until the transcript is finished, keeps a read-only original
   ├─ splits it into overlapping chronological sections
   ├─ local LLM extracts evidence per section (JSON, with verbatim quotes)
   ├─ code checks every quote against the transcript, drops what it cannot find
   ├─ local LLM double-checks decisions, action items and deadlines
   ├─ local LLM writes the narrative from verified evidence only
   └─ writes  ~/LocalMeetingAI/notes/<same name>.notes.<model>.md
```

## Status and credits

A personal project, shared in case it is useful: it works on the author's Mac (Apple
Silicon, 16 GB, macOS 26) and has automated tests, but it is not packaged or supported.
Start with `docs/FINDINGS.md` for what was learned, `docs/TEST_RESULTS.md` for what was
measured, and `vendor/README.md` for how the recorder changes are organised.

The recorder is [HushScribe](https://github.com/drcursor/HushScribe) by its authors (MIT);
this project adds a patch to it and is not affiliated with or endorsed by them. Speech
recognition is NVIDIA Parakeet via FluidAudio; notes are written by a local model through
Ollama. Licensed under MIT (see `LICENSE`).

The privacy templates in `templates/` are starting points, not legal advice, and using them
does not establish legal compliance.

## One app: HushScribe with Meeting Notes built in

Recording and notes live in a single app. HushScribe is built from source with
the Meeting Notes window added (it replaces HushScribe's Transcript Viewer and
its small built-in summary). All analysis is still done by `lma`, on this Mac.

Open it from the HushScribe menu-bar icon → **Meeting Notes**, or directly:

```bash
open -a HushScribe --args --open-notes
```

The window has a sidebar with two pages and Settings:

- **Home.** A banner to start, pause and stop Call Capture; a "ready for notes"
  card with a **Make notes** button once a recording has finished; meetings
  under **Today** and **Past**; and a side card naming the two models in use
  (speech-to-text and notes), each with a tick if available.
- **Meetings.** Every meeting on the left; on the right three tabs:
  - **Summary:** key points, decisions, action items with who and by when, open questions.
  - **Analysis:** how the discussion went, arguments, objections, qualifications,
    rejected proposals, terms, possibly misheard passages, and how far to trust the notes.
  - **Transcript:** the conversation by speaker and time, with search.
  A reference chip such as "Speaker 2 · 14:05" jumps to that line in the
  transcript. **Redo notes** (with a model chooser) and a Finder button sit in the header.
- **Rename** (pencil button, or right-click a meeting): changes the title and
  renames the transcript and notes files to match, keeping the date and time.
- **Delete** (bin button, or right-click): moves the recording, its notes and its
  preserved original to the Trash, after asking. They can be put back from the
  Trash until it is emptied.
- **Name a speaker:** click a speaker badge under the title ("Speaker 2") and type
  a name. It is shown throughout that meeting's summary, analysis and transcript.
  The transcript and notes files keep the original label; the name is stored
  separately in `state/speaker-names.json`.
- **Settings** opens HushScribe's settings (speech model, folders, microphone).
- **Start at login** tick box at the bottom of the sidebar.

**Titles.** When notes are made, the model names the meeting ("Hybrid
Thresholds and Ratchet Problem"). HushScribe's generic file name ("… Call
Recording.md") is renamed to carry that title, keeping the date and time, and
the notes file is named to match. Only the name changes, never the content. A
file you named yourself keeps its name. Turn this off with
`"rename_transcripts": false` in the config.

**Rebuilding.** `scripts/build_hushscribe_noaudio.sh --install` builds and
installs the merged app (interface code is in `app/MeetingNotes`, the HushScribe
changes in `vendor/hushscribe-local-meeting-ai.patch`). Builds are signed with a self-made certificate, "Local Meeting AI Signing", kept
in its own keychain (`~/Library/Keychains/local-meeting-ai-signing.keychain-db`;
its password is in `vendor/.signing-keychain-pass`, readable only by you). The
signature is therefore the same on every rebuild, and macOS keeps the Microphone
and Screen Recording permissions. If that keychain is ever removed, the script
falls back to ad-hoc signing and Screen Recording must be reset
(`tccutil reset ScreenCapture com.drcursor.hushscribe`) and granted again.

Clicking the menu-bar icon opens Meeting Notes. Option-click shows HushScribe's
original recorder panel (level meters, mute buttons, live transcript).

## Everyday use (terminal)

1. **Before the call:** open HushScribe from the menu bar and start **Call Capture**.
   It never starts by itself (auto-record is off).
2. **After the call:** stop the capture. If HushScribe asks you to name speakers,
   name only those you are sure of, or skip.
3. **Generate the notes** with one command:

```bash
lma latest --wait
```

4. **Read them:**

```bash
lma notes 1
```

`lma` with no arguments shows a menu with the same functions.

| Task | Command |
|---|---|
| Process latest meeting | `lma latest` (add `--wait` to wait for HushScribe to finish) |
| Process a selected transcript | `lma process "<file, name, or part of the name>"` |
| Process all unprocessed transcripts (also retries failed ones) | `lma all` |
| View meeting notes | `lma notes` lists; `lma notes 1` shows the newest; `--open` opens in an editor |
| Reprocess using a different LLM | `lma reprocess latest --model ministral-3:8b` |
| Check model availability | `lma models` |
| Verify local-only configuration | `lma verify` |
| Inspect current processing status | `lma status` |
| Process transcripts as they finish (foreground, Ctrl-C stops) | `lma watch` |
| File meetings under subjects and write the index across meetings | `lma index` (`--rebuild` files everything again) |
| Review leftover HushScribe temp audio and session records | `lma cleanup-temp` |
| Review files past the retention period | `lma retention --days 180` |
| Show configuration | `lma config` |

If `lma` is "command not found", either run it as
`~/Projects/local-meeting-ai/bin/lma`, or add `~/.local/bin` to your PATH once:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
```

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
  line in the transcript. Labels are copied from the transcript; the system
  never turns "Speaker 2" into a name.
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

**How long it takes.** On this MacBook Air (M5, 16 GB) Qwen3.5 9B generates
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

~/Projects/local-meeting-ai/ code, tests, synthetic sample; contains no meeting data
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
~/Projects/local-meeting-ai/scripts/offline_test.sh
```

It confirms the Mac is offline, processes the bundled synthetic meeting in a
temporary folder, reports PASS or FAIL, and removes the folder.

## Installation (already done on this Mac)

Recorded so the setup can be reproduced.

1. **HushScribe 3.5.0** (MIT), **patched no-audio build.** First the notarised
   `HushScribe.dmg` from the project's GitHub release was installed (SHA-256
   checked against the project's cask, notarisation checked with `spctl`). It
   was then replaced by a build from the same source with the code that writes
   call audio to a temporary file removed:
   `scripts/build_hushscribe_noaudio.sh --install` (which also builds in the
   Meeting Notes window). That needs only the Xcode
   command-line tools. The build is ad-hoc signed, so after each rebuild the
   Screen Recording permission must be reset and granted again: run
   `tccutil reset ScreenCapture com.drcursor.hushscribe`, reopen HushScribe,
   start Call Capture and allow the prompt. Keep only one copy of the app on
   disk, or macOS may decline capture. If HushScribe is
   ever updated or reinstalled from its DMG, `lma verify` warns and the script
   must be run again. The original app is kept as a zip in `vendor/`.
2. **Ollama 0.40.16** was already installed. Model: `ollama pull qwen3.5:9b`
   (7.6 GB, Apache 2.0, MLX build, 4-bit `nvfp4` quantisation).
3. **This project:** `scripts/install.sh` creates the data folders with
   owner-only permissions, excludes them from Time Machine and Spotlight, writes
   a default config, copies the templates, links `lma` into `~/.local/bin`, and
   sets HushScribe's transcript folder (only if not already set). It needs no
   sudo, installs nothing and overwrites nothing.

Python: the macOS system Python 3.9 is used. There are no third-party packages.

## First-time steps only you can do

1. Open **HushScribe** once. Read and accept its disclaimer, grant
   **Microphone** and **Screen Recording** when asked (the second is how macOS
   lets it hear the other participants), and let it download the Parakeet
   speech model (about 600 MB, one time).
2. In HushScribe → Settings, confirm: transcription model **Parakeet-TDT v3**;
   meetings folder `~/LocalMeetingAI/transcripts`; **Auto-record meetings off**.
   Leave "Hide from screen sharing" on. Whisper Large v3 is an optional
   alternative you can download there.
3. Make a short test call (or play a video while speaking) with Call Capture,
   stop it, then run `lma latest --wait`.
4. Run `lma verify`, then the offline test above with Wi-Fi off.
5. Read `docs/PRIVACY_CHECKLIST.md` and adapt the three templates in
   `~/LocalMeetingAI/config/`.

**Telling remote voices apart.** With "Tell remote voices apart" on (sidebar, on by default),
the other side's sound is held in memory during a capture and discarded when it ends. It is
never saved to disk. When the capture stops, the voices are grouped and the transcript's "Them"
lines become "Speaker 2", "Speaker 3", ...; give them names in the Transcript tab. Grouping makes
mistakes, mostly on turns of a few seconds, and has only been tested on computer voices so far
(`docs/TEST_RESULTS.md`). Memory: about 115 MB per hour of call, up to four hours.

**Timing a talk rehearsal.** Capture yourself giving the talk (Start capture, speak, Stop), then
open the Timing tab: total length, pace in words a minute, the length of each part between
pauses of four seconds or more, and how far over or under your slot you were. For meetings the
same tab shows how long each person spoke. No notes need to be generated for it.
Captures made since 2026-12-12 are measured: the recorder writes, hidden in each transcript line,
when the speech began and how long it lasted (`<!--t 12.34 8.60-->`: seconds from the start of the
capture, then length), found from the loudness of the sound before it is discarded. The tab says
"Measured by the recorder" for these. Older transcripts only have a clock time per line, so their
figures are estimates good to a few seconds, and the tab says so.

HushScribe limitations that affect transcripts (from its documentation):
browser-based calls are not auto-detected (irrelevant with auto-record off; Call
Capture then records all system audio); speaker separation is imperfect,
especially with laptop speakers rather than a headset; macOS re-asks for Screen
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
~/Projects/local-meeting-ai/scripts/run_tests.sh
```

71 automated tests on synthetic transcripts cover: transcript detection and
completion, long-transcript chunking, timestamp preservation, speaker
attribution, duplicate prevention, retries, error handling, model and server
unavailability, output format, offline (loopback-only) operation, memory
constraints, log hygiene, permissions and retention. Results and the real-model
end-to-end run are in `docs/TEST_RESULTS.md`; a full sample output is in
`samples/`.

## Licences and versions

| Component | Version | Licence |
|---|---|---|
| HushScribe | 3.5.0 | MIT |
| Parakeet-TDT v3 (via FluidAudio) | downloaded by HushScribe | CC-BY-4.0 (model), Apache 2.0 (FluidAudio) per their publishers; not re-verified here |
| Ollama | 0.40.16 | MIT |
| Qwen3.5 9B (`qwen3.5:9b`) | digest `d63f830f28d5` | Apache 2.0 |
| Ministral 3 8B (`ministral-3:8b`, Q4_K_M, 6.0 GB) | digest `1922accd5827` | Apache 2.0 per its Ollama page |
| This project | 1.0.0 | Yours; Python standard library only |

## Transcript clean-up, asides, names and the glossary (HushScribe 2.0)

- **Recording.** The built-in recorder no longer cuts speech every 6 seconds. It transcribes at
  pauses, or after about 14 seconds at the quietest recent moment, and keeps the half second
  before speech is detected, so words at the joins are no longer lost or invented.
- **Clean-up** (`meetingai/cleanup.py`). Before a transcript is shown or summarised, its pieces are
  joined into paragraphs, fillers and repeated words are removed, and spelled-out numbers become
  digits. The transcript file on disk is never changed.
- **Asides.** Your own speech that overlaps the remote audio (rehearsing, talking to someone in the
  room, loudspeaker echo) is labelled "You, aside", shown greyed in the transcript and left out of
  the notes. The notes say how many passages were treated this way.
- **Names.** Where a remote speaker is introduced by name ("I invite Ms X of Y", "I am X from Y"),
  the transcript shows "X, Y · as introduced" at that point. It is taken from the words and
  checked against them, never from the voice, and the speaker label is kept.
  Where a numbered voice ("Speaker 2") was introduced under one name only, that name is offered
  next to its badge ("Mara Quill?"). Clicking opens the naming box with it filled in; nothing is
  applied until you save, because the voice grouping can be wrong.
- **Glossary.** `~/LocalMeetingAI/config/glossary.txt` holds `heard = meant` lines for terms the
  recogniser gets wrong. They are corrected on display and before notes are written.
- **Summary.** An opening line, then one section per agenda item or presenter with one-line
  bullets, each ending in a reference to the transcript.
- **Titles.** The meeting is named after the event or group when the participants name it. Redoing
  notes may replace a title this program made; a title you typed is never replaced.
- **Buttons.** "Redo notes" replaces the notes shown. "Add notes from…" writes a second set with
  another model and keeps the first; a "Notes by" picker switches between them.

## Summary and analysis as separate actions

- `lma rewrite <transcript> --part summary|analysis [--model M]` writes one part again from the
  points already verified for that meeting. The model does not re-read the transcript, so it
  takes a few minutes. In the app this is the "Rewrite summary" / "Rewrite analysis" menu.
- `summary_model` and `analysis_model` in `config.json` set a different writer for each part
  (default: the main model writes both).
- Tested 2026-11-22 on two synthetic meetings with the same verified points: qwen3.5:9b stayed
  within the evidence in both parts; ministral-3:8b added years, causes and critical remarks that
  were not in the evidence and ignored format rules. The default therefore stays qwen for both.

## Queue, export, glossary editor and recorder options (2026-11-22)

- **Queue.** Asking for notes while another job is running queues the request; it starts when
  the current one ends. One model runs at a time: two would not fit in 16 GB of memory.
- **Copy and export.** The Copy button's arrow copies summary, analysis and transcript together,
  or saves them as one Markdown file.
- **Glossary.** "Glossary" in the sidebar edits `config/glossary.txt`; "Fix a word" above the
  transcript adds one correction.
- **English-only speech model** (sidebar): Parakeet v2 in place of the multilingual v3. Needs an
  app restart and a download of about 600 MB on first use.
- **Cancel speaker echo** (sidebar): macOS voice processing on the microphone, so speaker output
  is not transcribed as "You". Off by default; not yet tried on a live recording.
- **Notes.** Action items now include stated intentions ("we will publish…") and requests to
  participants; each point records who was speaking when the transcript shows it.

## Summary, Notes and Analysis are three separate parts (2026-11-24)

Each has its own prompt and can be generated again on its own (`lma rewrite --part summary|notes|analysis`).

- **Summary**: an opening line, then bullets per agenda item.
- **Notes**: the user's filing template, with labels fixed in code. Interview: What they think /
  What they gave me that I didn't have / What to follow up / Who they pointed me to. Meeting:
  Discussed / Decided / Actions. `--kind interview|meeting` overrides the automatic choice.
  Bullets without a reference to the transcript are dropped; "Copy notes" removes the references.
- **Analysis**: What was at stake / Positions / Agreement and disagreement / What was left open /
  What follows from this / Reading between the lines (at most four, each marked
  "Interpretation:" and citing the lines it rests on).

Recorder: the speech model (English Parakeet v2 or multilingual Parakeet v3) is chosen next to the
record button and applies to the next recording; a recording stops by itself after one minute
without speech (sidebar option).

## Subjects across meetings (2026-12-12)

The Subjects page (sidebar) and `~/LocalMeetingAI/index/syntopicon.md` list, under each subject
heading, what every meeting said about it: the topics filed there and their verified points
(decisions, actions, deadlines, open questions, objections and so on), each with the time it was
said. In the app a time opens that meeting's transcript at that line; "See also" links headings
that were filed on the same topics.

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
