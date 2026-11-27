# Optional enhancements

Not built. Listed roughly by value for the effort.

1. **Benchmark second model.** `ollama pull ministral-3:8b` (about 6 GB), then
   `lma reprocess latest --model ministral-3:8b` writes a second notes file next
   to the first for side-by-side comparison. A small script could diff the two
   verification reports (items kept, items rejected, citation errors).
2. **Scoring harness.** A set of synthetic transcripts with hand-written ground
   truth (decisions, actions, deadlines) to measure recall and false positives
   per model and per context size, so model choices rest on numbers.
3. **Done 2026-11-20: patched HushScribe build without temporary audio.** See
   `docs/PRIVACY_CHECKLIST.md`. A follow-up would be in-memory speaker
   separation so remote participants get distinct labels with no file.
4. **Outbound firewall rule for HushScribe** (LuLu or Little Snitch): block all
   connections after models are downloaded, giving HushScribe the same
   kernel-level guarantee the Ollama sandbox provides.
5. **Glossary file.** A user-maintained list of domain terms and names, used to
   flag likely mistranscriptions ("elicit station" for "elicitation") in section 12.
6. **Speaker-name map per meeting.** A sidecar file mapping "Speaker 2" to a
   name, applied only at render time and only when you supply it, so the
   transcript stays untouched.
7. **Larger context for long meetings.** `lma --context 32768 latest` halves the
   number of sections for a two-hour call; watch memory with `lma status`.
8. **Thinking mode for the verification pass only** (`think: true` just for the
   second-pass check) to trade time for stricter checking of decisions.
9. **Cross-meeting index.** A local, plain-text index of decisions and open
   questions across meetings (no embeddings service; `grep`-able Markdown).
10. **Finder Quick Action or Shortcut** that runs `lma latest --wait` when you
    stop a recording, as an alternative to `lma watch`.
11. **Encrypted sparse-bundle for the data folder**, mounted only while working,
    for a second layer on top of FileVault.
12. **Git repository for the code** (`git init`, local only) to track your
    prompt and configuration changes; `.gitignore` already excludes data.
