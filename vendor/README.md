# Recorder source (HushScribe)

The recorder is [HushScribe](https://github.com/drcursor/HushScribe) v3.5.0
(commit `51103f0`, MIT, see `HUSHSCRIBE-LICENSE`) with the changes in
`hushscribe-local-meeting-ai.patch`. `scripts/build_hushscribe_noaudio.sh`
clones upstream into `vendor/hushscribe-build`, applies the patch and builds.

The same changes are kept as separate commits on the `local-meeting-ai` branch
of a HushScribe fork, [ssaillant/HushScribe](https://github.com/ssaillant/HushScribe/commits/local-meeting-ai),
which is where they are easiest to read:

| Commit | What it does | Offered upstream |
|---|---|---|
| Transcribe at pauses instead of every 6 seconds | Stops words being lost or invented where audio was cut | yes, branch `fix/pause-aware-segmentation` |
| Never write call audio to disk | Removes the temporary audio buffer | yes, as an optional setting, branch `feature/optional-audio-buffer` |
| Detect a meeting by who is using the microphone | Auto-capture for call apps and browser meetings, not for dictation | not yet |
| Optional echo cancellation on the microphone | A call played aloud is not transcribed twice | not yet |
| Choice between Parakeet v2 and v3 | English-only model avoids stray foreign-language lines | not yet |
| Embed the Meeting Notes window | Makes recorder and notes one app | no, specific to this project |
| Tell remote voices apart from sound kept in memory | "Them" becomes "Speaker 2", "Speaker 3" after the call; nothing is written to disk | not yet |
| Close a system-audio stream opened after the capture was stopped | The purple recording indicator no longer stays on after a quick start and stop | not yet |
| Write the exact start and length of each piece of speech | Timing without keeping audio | not yet |

To regenerate the patch after changing the build copy:

    git -C vendor/hushscribe-build diff 51103f0 HEAD > vendor/hushscribe-local-meeting-ai.patch

Nothing from upstream is redistributed in binary form. The build reuses the
icon and the precompiled `mlx.metallib` from a HushScribe.app you installed
yourself.
