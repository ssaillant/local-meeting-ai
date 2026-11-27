# Legitimate interests assessment (LIA): local call transcription and notes

> **Editable working template. Not legal advice and not evidence of compliance.**
> It follows the common three-part structure (purpose, necessity, balancing) used
> for assessing "legitimate interests" under the GDPR / UK GDPR. Whether that
> legal basis is available to you at all, whether consent or another basis is
> required instead, and whether separate laws on recording communications apply,
> are questions for your data protection officer or legal adviser. Completing
> this form does not answer them. Bracketed text is to be replaced.

| | |
|---|---|
| Controller | [ORGANISATION / YOURSELF] |
| Assessed by | [NAME, ROLE] |
| Date / review date | [DATE] / [DATE] |
| Reviewed by (DPO / legal) | [NAME or "not yet reviewed"] |

## 0. Description of the processing

- **What:** speech in video calls is transcribed on the user's Mac (HushScribe);
  a local language model (Ollama) then produces written notes from the transcript.
- **Data:** names or voice-derived speaker labels, everything said in the call
  (which may include opinions, professional information, and occasionally
  [special-category data? describe or state "not expected"]).
- **Data subjects:** [colleagues / external experts / officials / others].
- **Storage:** local, FileVault-encrypted disk, folder restricted to the user;
  no cloud synchronisation; no audio retained after the call.
- **Recipients:** [none / named].
- **Retention:** [PERIOD].

Facts about the tools that this assessment relies on (verify they still hold;
see `docs/PRIVACY_CHECKLIST.md`):

- [ ] `lma verify` shows no FAIL lines on the date of this assessment.
- [ ] Temporary audio is deleted at the end of calls (`lma cleanup-temp` finds none).
- [ ] Auto-record is off; transcription is started deliberately per call.

## 1. Purpose test: is there a legitimate interest?

- What are you trying to achieve? [ ]
- Who benefits (you, your organisation, participants, the public)? [ ]
- What would happen if you could not do this? [ ]
- Is the purpose lawful, clearly stated and specific? [ ]
- Are there ethical or professional-conduct concerns (confidential
  consultations, source protection, privileged discussions)? [ ]

## 2. Necessity test: is the processing needed for that purpose?

- Does a full transcript actually serve the purpose, or would manual notes do? [ ]
- Could you achieve it less intrusively (transcribe only your own microphone,
  only parts of the meeting, only meetings of a certain type)? [ ]
- Is keeping the full transcript necessary once notes exist? For how long? [ ]
- Why is on-device processing chosen over a hosted service? [ ]

## 3. Balancing test: do the individuals' interests override yours?

**Nature of the data**

- Is anything sensitive, confidential or special-category likely to be said? [ ]
- Are any participants in a vulnerable or dependent position (junior staff,
  interviewees, people who cannot easily object)? [ ]

**Reasonable expectations**

- Do participants know transcription happens? How are they told? [ ]
- Would they expect it in this kind of call? Would any be surprised or object? [ ]
- Is there an existing relationship that makes it more or less expected? [ ]

**Likely impact**

- What could go wrong for a participant (misattribution by speaker separation,
  transcription error presented as a quotation, disclosure if the laptop is
  compromised, chilling effect on candid discussion)? [ ]
- How likely and how severe? [ ]

**Safeguards in place** (tick only what is true)

- [ ] Participants are informed in advance (standing notice) and at call start.
- [ ] Any participant can object, and transcription is then switched off.
- [ ] No audio retained; processing entirely on-device; no cloud services.
- [ ] Encrypted disk; owner-only folder permissions; no cloud backup.
- [ ] Speaker labels are not converted to names automatically.
- [ ] Notes mark interpretation and inference separately from what was said, and
      are checked against the transcript before being relied on or shared.
- [ ] Defined retention period with periodic review (`lma retention`).
- [ ] Certain meeting types are excluded: [LIST].

## 4. Outcome

- [ ] Legitimate interests **can** be relied on, with the safeguards above.
- [ ] Legitimate interests **cannot** be relied on; alternative: [consent / do not process].
- [ ] Further advice needed before deciding.

Reasoning: [ ]

Open issues and owner: [ ]

Signed: [NAME, DATE]
