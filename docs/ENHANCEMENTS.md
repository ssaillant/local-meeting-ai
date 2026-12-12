# Optional enhancements

Updated 2026-12-12.

## Built since this list was first written

- **Recorder without temporary audio** (2026-11-20). See `docs/PRIVACY_CHECKLIST.md`.
- **Glossary** (2026-11-22): `config/glossary.txt`, edited from the sidebar or "Fix a word".
- **Speaker names per meeting** (2026-11-22): click a speaker badge; applied on display only.
- **Git repository for the code** (2026-11): local commits; `.gitignore` excludes data.
- **Interview and meeting note templates** (2026-11-24).
- **Echo cancelling option and choice of speech model** (2026-11-22). The echo option has not
  been tried on a live call.
- **Telling remote voices apart in memory** (2026-11-28). Tested on computer voices only.
- **Timing tab for rehearsals and meetings** (2026-12-02), measured exactly for captures made
  since 2026-12-12.
- **Names offered for numbered voices from introductions** (2026-12-12).
- **Index of subjects across meetings** (2026-12-12): `lma index`, the Subjects page.

## Decided against

- **Remembering voices across calls.** It would keep voice fingerprints on disk. Declined by the
  user on 2026-12-12; do not build without a new explicit request.

## Not built, roughly by value for the effort

1. **Scoring harness.** Synthetic transcripts with hand-written ground truth (decisions, actions,
   deadlines) to measure recall and false positives per model and per context size, so model
   choices rest on numbers.
2. **Benchmark a second model.** `lma reprocess latest --model ministral-3:8b` writes a second
   notes file; a small script could compare the two verification reports. (A first comparison on
   2026-11-22 kept qwen3.5:9b as the default.)
3. **Outbound firewall rule for HushScribe** (LuLu or Little Snitch): block all connections now
   that the models are downloaded, giving the recorder the same guarantee the Ollama sandbox gives.
4. **Merging and renaming subject headings by hand** in the Subjects page, for headings the model
   split or named badly.
5. **Thinking mode for the verification pass only**, trading time for stricter checking of
   decisions.
6. **Larger context for long meetings.** `lma --context 32768 latest` halves the number of
   sections for a two-hour call; watch memory with `lma status`.
7. **Encrypted sparse bundle for the data folder**, mounted only while working, as a second layer
   on top of FileVault.

## Still to be tried on real use

Voice separation on a real multi-person call, rehearsal timing on a real rehearsal, exact timings
on a live capture (checked so far with a synthetic sound file fed at live speed), echo cancelling
on a live call, the name suggestion on a call with introductions, and the subject index on real
meetings.
