# Meeting confidentiality checklist

> **Editable template. A working aid, not legal advice and not proof of
> compliance.** Adapt it to your organisation's rules and the law that applies
> to the people on the call.

## Before the call: should this meeting be transcribed at all?

- [ ] Every participant has seen the standing notice, or will be told at the start.
- [ ] No participant has objected to transcription.
- [ ] The meeting is not in an excluded category: [legally privileged / HR or
      personal matters / confidential sources / under NDA or Chatham House rule
      that forbids records / classified or export-controlled / OTHER].
- [ ] Recording law for every participant's location has been considered
      (some places require all parties' consent).
- [ ] The host organisation's or platform's rules allow a participant to transcribe.
- [ ] If unsure about any of the above: **do not transcribe.**

## Before the call: machine

- [ ] HushScribe auto-record is off; I start capture deliberately.
- [ ] `lma verify` was run recently and shows no FAIL lines.
- [ ] No notes are being generated right now (transcription and summarization run one after the other).
- [ ] I am not screen-sharing a window that shows earlier transcripts or notes.

## At the start of the call

- [ ] I said that a local transcript is being made and that no audio is kept.
- [ ] I offered to switch it off, and did so if anyone asked.
- [ ] Late joiners were told.

## During the call

- [ ] If the discussion moves to an excluded topic, I pause or stop capture.
- [ ] If someone asks to go off the record, I pause capture for that part.

## After the call

- [ ] Capture is stopped; HushScribe finished writing the transcript.
- [ ] I did not replace speaker labels with names unless I am certain who spoke.
- [ ] Notes generated with `lma latest`; "Transcript integrity" and
      "Verification report" sections read.
- [ ] Decisions, action items, deadlines and any quotation I intend to use were
      checked against the transcript itself.
- [ ] Anything a participant asked to be off the record was removed from the
      transcript and the notes were regenerated.
- [ ] `lma cleanup-temp` shows no leftover temporary audio (matters after a crash or force-quit).

## Before sharing anything derived from the call

- [ ] Sharing is consistent with what participants were told.
- [ ] The text is marked as machine-assisted notes, not a verbatim record.
- [ ] Statements are attributed to people only where I have verified the attribution.
- [ ] Shared through a channel appropriate to the sensitivity. (Sharing moves the
      content off this Mac; the local-only guarantees stop there.)

## Periodically

- [ ] `lma retention --days [N]` reviewed; expired transcripts and notes deleted.
- [ ] Standing notice and assessment reviewed on [DATE].
