# What was learned, for anyone building the same thing

Notes from building a fully local meeting-notes system on a 16 GB Apple Silicon
Mac. Each point cost time to find; none is specific to this code base.

## Speech recognition

- **Fixed-interval flushing loses words.** Sending continuous speech to the
  recogniser every N seconds cuts words in half; each piece is then
  transcribed without context, so words at the joins are dropped or replaced
  by plausible inventions ("is a very", "the first time"), and every piece
  gets a capital letter and a full stop. Cutting at the quietest moment of
  the last few seconds, and keeping half a second of audio from before the
  voice detector fires, took a scripted test from a damaged phrase every few
  lines to 372 of 374 words in order.
- **A multilingual model will switch language** on a short, quiet phrase
  ("thank you very much" came out in Polish). An English-only model avoids
  it when the meeting is in English.
- **Two channels are worth more than speaker separation.** Microphone and
  system audio arrive separately, which reliably tells "me" from "them". It
  also reveals when the user is talking over the meeting (rehearsing,
  speaking to someone in the room, or loudspeaker echo), which a
  single-stream recorder cannot know. Those passages are kept out of the notes.
- **Never keeping audio has a price.** Words lost at capture cannot be
  recovered later. Telling the remote voices apart is still possible if the
  call's sound is held in memory until the capture ends and then discarded
  (about 115 MB an hour), but it cannot be redone afterwards.

## Notes from a small local model

- **Verify, do not trust.** The model proposes points with a verbatim quote;
  code looks the quote up in the transcript and drops what it cannot find.
  Decisions, action items and deadlines get a second model check against the
  cited passage. Prose is written only from the surviving points.
- **Let the model choose, let code enforce.** Asked to shorten a summary to
  12 sections and 44 bullets, a 9B model returned nearly everything. Asked
  to return the *numbers* of the bullets to keep, with the limits in the JSON
  schema, it complied, and the kept bullets are copied unchanged by code.
- **Clean the transcript before the model sees it.** Joining fragments,
  removing fillers and writing numbers as digits is deterministic, cuts the
  input by a large fraction and removes most of the garbage the model would
  otherwise repeat.
- **Names come from the words, not the voice.** In a chaired meeting the
  chair names each speaker. Extracting those introductions and checking them
  against the transcript gives names without voice identification.
- **Reading is the slow part.** Extracting evidence takes most of the time;
  rewriting the summary or the analysis from saved evidence takes a minute
  or two, so the two can be redone separately, with different models.
- **A livelier writer is not a more faithful one.** Given identical verified
  points, one 8B model added years, causes and critical remarks that were
  not in the evidence. Compare models on synthetic meetings whose content
  you know, not on benchmarks.

## Running it

- **Keep the Mac awake.** An idle sleep stalled one run for four hours;
  `caffeinate -i -w <pid>` for the duration of a run fixes it.
- **Code signing and permissions.** macOS ties Screen Recording permission
  to the code signature. An ad-hoc signature changes on every build and the
  permission silently stops working; a stable self-made certificate keeps
  it. Two app bundles with the same identifier on disk also confuse it.
- **Test on synthetic meetings only.** The synthetic generator in `tests/`
  reproduces the recorder's defects (fragments, fillers, shared speaker
  label, overlapping asides), so the pipeline can be developed without real
  meeting content ever reaching a development tool.
