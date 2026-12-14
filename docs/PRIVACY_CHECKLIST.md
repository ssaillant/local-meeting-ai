# Privacy and security checklist

What the system does to keep meeting content on this Mac, what was verified and
how, and what remains outside its control. Nothing here establishes legal
compliance; see `templates/` for editable working documents.

## Verified properties

| Requirement | How it is met | How it was verified |
|---|---|---|
| No cloud inference | The client refuses any Ollama host that is not loopback (config validation and again in the client). Proxies are bypassed. The server `lma` starts has `OLLAMA_NO_CLOUD=1` and runs under a macOS sandbox profile that denies all non-loopback network traffic. | Unit tests (`LocalOnly`, `OfflineAndHygiene`); live sandbox test: the sandboxed server could not reach the internet while serving local requests (see README, Test results). |
| API not exposed to the LAN | Server is started with `OLLAMA_HOST=127.0.0.1:11434`; inbound non-loopback traffic is denied by the sandbox. | `lma verify` inspects the listening socket with `lsof`. |
| No external transcription API | HushScribe runs Parakeet-TDT v3 on-device. Its source (v3.5.0) contains no network code other than model downloads from Hugging Face. | Source read, grep for `URLSession`, `URLRequest`, analytics and update frameworks: none found. |
| No telemetry in our code | Python standard library only; no third-party packages; the only network destination is `127.0.0.1`. | Test `test_no_third_party_or_network_modules_in_source`; socket-level test that processing opens no non-loopback connection. |
| No meeting content in logs | `logs/lma.log` records hash prefixes, counts and timings. Any value that is not a plain token is replaced by `<redacted>`. File names are never logged (they can contain meeting titles). Ollama server output is discarded. | Test `test_log_and_job_registry_contain_no_meeting_content`. |
| Restrictive permissions | Every data folder is `0700`; files written by `lma` are `0600`; preserved originals are `0400`. | Tests; `lma verify`. |
| Transcripts outside synced folders | Data is in `~/LocalMeetingAI`. The installer refuses known cloud-sync locations; `lma verify` re-checks. iCloud Desktop/Documents sync was off at install time. | `lma verify`. |
| No cloud backups of the data folder | Folder is excluded from Time Machine and Spotlight indexing. No Time Machine destination was configured at install time. | `tmutil isexcluded`; `lma verify`. |
| Encryption at rest | FileVault is on; swap is encrypted. | `fdesetup status`, `sysctl vm.swapusage`; `lma verify`. |
| Original transcript preserved | A byte-identical read-only copy is stored in `originals/` before analysis; the source file is never modified. | Test `test_original_is_preserved_untouched_and_outputs_are_private`. |
| No automatic deletion | Retention is "keep forever" by default. `lma retention` and `lma cleanup-temp` only list files and delete after you type `DELETE`. | Test `test_retention_lists_but_never_deletes_without_confirmation`. |
| No meeting content in Git | Data folder is separate from the code; `.gitignore` blocks data folders and audio; no Git remote is configured. Only synthetic transcripts are in the repository. | `lma verify`. |
| Capture is not automatic unless you switch it on | Automatic capture is off by default and `lma` never starts HushScribe. If you turn it on in the recorder, Home shows "Auto-capture is on". | `defaults read com.drcursor.hushscribe`; `lma verify`. |
| Sequential operation | `lma` refuses to load the LLM while a call is being captured or a transcript is being written, allows one run at a time, loads one model, and unloads it when finished. | Tests `test_capture_in_progress_blocks_summarization`, `test_model_is_unloaded_after_a_run`. |

## Residual storage: where meeting content can exist besides the transcript

Found by reading HushScribe v3.5.0 source, not from its documentation.

1. **Temporary audio of remote participants: removed at source (2026-11-20).**
   Stock HushScribe 3.5.0 writes system audio (the other participants) to
   `$TMPDIR/hushscribe_sys_audio_<uuid>.wav` during every capture, despite its
   README. It deletes the file only at the end of a normal Call Capture, so the
   file was left behind after a crash or force-quit, after every Voice Memo,
   and whenever capture restarted mid-session (all three observed on this Mac).
   **The installed app is now a build from the same source with that code
   removed** (`vendor/hushscribe-local-meeting-ai.patch`, built by
   `scripts/build_hushscribe_noaudio.sh`). Captured audio stays in memory only.
   `lma verify` checks the installed binary and warns if a stock build is
   present again, for example after an update or reinstall.
   What the patch costs: nothing observable in this version. The buffer existed
   for post-call speaker separation, but 3.5.0 writes remote speech as
   "Speaker 2" and its relabelling step only looks for the label "Them", so the
   separation never reached the transcript. Remote participants appear under one
   label, as they did before.
   What it changes: the app is self-built and ad-hoc signed instead of notarised
   by its developer. macOS ties Microphone and Screen Recording permission to
   the signature, so they must be granted again after each rebuild. The
   original notarised app is kept at `vendor/HushScribe-3.5.0-notarised-original.zip`.
2. **Session records (HushScribe).** A second copy of each transcript's text is
   written to `~/Library/Application Support/HushScribe/sessions/*.jsonl` and is
   never deleted by the app. Not in the Time Machine exclusion. `lma
   cleanup-temp` lists them and deletes on confirmation.
3. **"Transcribe File" (HushScribe).** Importing an existing audio/video file
   still creates a temporary 16 kHz WAV copy, deleted when processing ends. Not
   patched: it only applies to audio files you already have and choose to import.
4. **Deleted data is not securely erased.** Deleting a file on an APFS SSD
   removes the reference; blocks are reclaimed later. FileVault is what protects
   them.
5. **Swap and memory.** Transcript text and model context can be paged to swap
   under memory pressure. Swap is encrypted and cleared on restart.
6. **Ollama.** `lma` sends transcript text to the local server in request
   bodies; the server keeps it in memory (prompt cache) until the model is
   unloaded, which `lma` does at the end of each run. Ollama does not log
   request bodies unless `OLLAMA_DEBUG` is set; `lma` forces it off and discards
   the output of the server it starts. If you run the **Ollama desktop app**
   instead, it writes `~/.ollama/logs/` and its settings (including cloud
   features) are outside `lma`'s control: `lma verify` warns in that case.
7. **Intermediate analyses.** Per-section JSON extracted by the model is kept in
   `~/LocalMeetingAI/state/work/` so failed jobs can resume. It contains meeting
   content, is owner-only, and is covered by `lma retention`.
   The index of subjects (`~/LocalMeetingAI/index/` and `state/syntopicon.json`) also holds
   meeting content: headings, topic summaries and verified points copied from the notes. It
   is owner-only, sits inside the data folder (so it is not backed up or indexed by
   Spotlight), and is rebuilt from the notes that exist, so deleting a meeting's notes
   removes it from the index the next time the index is written (at once when the meeting is
   deleted in the app or by `lma retention`).
8. **Spotlight, Quick Look, editors.** Indexing of the data folder is disabled,
   but opening notes in an editor may create that editor's own recents, caches
   or cloud-synced state.
9. **Terminal output.** `lma` prints file names and counts, not content; `lma
   notes` displays notes through `less`, which leaves no file.
10. **Model downloads.** HushScribe downloads Parakeet (and optional models)
    from Hugging Face on first use; Ollama downloads models from its registry.
    These are the only network activity and carry no meeting content.

## Not verified / outside this system

- **HushScribe at runtime.** Its privacy properties were assessed by reading
  source for the v3.5.0 tag; the notarised binary was not reverse-engineered,
  and it was not run under a network monitor because capture needs your
  microphone and screen-recording permission. Its dependencies (FluidAudio,
  WhisperKit, MLX) were not audited. An outbound firewall such as LuLu or
  Little Snitch can confirm it makes no connections during a call.
- **The other side of the call.** Zoom, Teams and other platforms process the
  call in their own cloud regardless of this system.
- **Compromise of the Mac or your account** defeats all of the above.
- **Legal position.** Whether you may transcribe a given call depends on
  consent and recording law where the participants are. The templates are
  starting points only.

## Routine

- Before first real use, and after any macOS, Ollama or HushScribe update: `lma verify`.
- After a HushScribe crash or force-quit: `lma cleanup-temp`.
- Periodically: `lma retention --days N`.
- After updating HushScribe: re-read its changelog; items 1-3 above describe v3.5.0.
