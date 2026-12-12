"""Prompts and JSON schemas for the map (extract), reduce (synthesize) and
verify passes. Kept in one file so they can be reviewed and tuned easily."""
from __future__ import annotations

ITEM_TYPES = [
    "key_point", "argument", "objection", "qualification", "minority_position", "decision",
    "proposal_not_adopted", "action_item", "deadline", "open_question",
    "terminology", "uncertain_passage",
]
BASES = ["explicit", "interpretation", "inference"]

EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "topics": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "start": {"type": "string"},
                    "summary": {"type": "string"},
                },
                "required": ["title", "start", "summary"],
            },
        },
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": ITEM_TYPES},
                    "statement": {"type": "string"},
                    "reasoning": {"type": "string"},
                    "speaker": {"type": "string"},
                    "timestamp": {"type": "string"},
                    "quote": {"type": "string"},
                    "basis": {"type": "string", "enum": BASES},
                    "owner": {"type": "string"},
                    "due": {"type": "string"},
                    "who": {"type": "string"},
                },
                "required": ["type", "statement", "speaker", "timestamp", "quote", "basis", "who"],
            },
        },
        "people": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "timestamp": {"type": "string"},
                    "quote": {"type": "string"},
                },
                "required": ["name", "timestamp", "quote"],
            },
        },
        "meeting_name": {"type": "string"},
    },
    "required": ["topics", "items"],
}

VERIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["supported", "partial", "unsupported"]},
        "reason": {"type": "string"},
    },
    "required": ["verdict", "reason"],
}

EXTRACT_SYSTEM = """You are a meticulous analytical note-taker for expert discussions (philosophy, \
technical research, law, policy). You read one chronological section of a meeting transcript and \
extract structured evidence. You never add outside knowledge.

Transcript lines look like:  [HH:MM:SS] Speaker label: text
"You" is the person who recorded the meeting. Other labels ("Speaker 2", "Them", or names) are \
used exactly as written. IMPORTANT: "Them" covers EVERYONE on the remote side. Numbered labels \
("Speaker 2", "Speaker 3") come from automatic grouping by voice: usually one person each, but \
the grouping makes mistakes, so one label can still cover SEVERAL different people (a chair and \
each person the chair gives the floor to). Work out who is talking from the words: a chair saying "I invite Ms X of Y, you have the floor", or a person \
saying "I am X from Y". Never guess a name that is not spoken in the transcript.

Return JSON with:

"topics": the subjects discussed in this section, in order. For each: a short title, the \
timestamp where it starts, and a 2-4 sentence summary that keeps the technical substance.

"items": every substantive point, each tied to ONE transcript line. Fields:
- type: one of
    key_point           a fact, figure, result, announcement, plan or update that a speaker reports \
(use this for presentations and briefings; keep every number, date and name)
    argument            a claim or position together with the reasons given for it
    objection           a counterargument or challenge to something said
    qualification       a caveat, condition, limit or hedge on a claim
    minority_position   a view held by one participant that others did not accept
    decision            something the participants EXPLICITLY agreed or decided
    proposal_not_adopted a proposal the transcript shows being rejected, deferred or parked \
(a proposal that is later agreed is a decision; one that is simply made is an argument)
    action_item         something a person says they, their organisation or a named party WILL do \
after the meeting ("I will send...", "we will publish the template in April", "the secretariat \
will circulate the agenda"), a task assigned to someone, or a request to the participants with \
something to do ("please register by..."). Record EVERY one of these; they are easy to miss in \
presentations
    deadline            an explicitly stated date or time limit
    open_question       a question left unresolved
    terminology         a technical term, definition or precise formulation worth keeping
    uncertain_passage   any line with garbled, repeated, out-of-place or nonsensical words \
that suggest a speech-recognition error, or whose meaning is ambiguous
- statement: one precise sentence (two at most). Keep technical terms and qualifications.
- reasoning: the supporting reasoning as given by the speaker, in one sentence ("" if none).
- speaker: the speaker label of the cited line.
- timestamp: the HH:MM:SS of the cited line, copied exactly.
- quote: 5 to 20 consecutive words copied VERBATIM from that line: the few words that best \
support the statement, never the whole line. Do not paraphrase or correct them.
- basis: "explicit" if the speaker said it directly; "interpretation" if it is your reasonable \
reading of what was meant; "inference" if it is an implication nobody stated.
- owner: for action_item only, who will do it: the person or organisation speaking when they \
say "I will"/"we will", or whoever is named ("the secretariat", "all participants"). Use a name \
or organisation spoken in the transcript, else the speaker label ("" if truly unclear).
- due: for action_item or deadline only, the deadline in the speaker's own words ("" if none \
was stated).
- who: ALWAYS fill this in when you can tell who is speaking the cited line: "Name, Organisation" \
(or just the organisation, or the role "Chair"). Work it out from the most recent introduction \
before that line ("I invite X of Y, you have the floor", "I am X from Y") or from the list of \
people already introduced. A chair who gives the floor and thanks speakers is "Chair". Use "" only \
when you genuinely cannot tell, and always for lines spoken by "You".

"people": each place in this section where a new person starts speaking and is named, either by \
the chair's introduction or by themselves. name: "Name, Organisation" as spoken. timestamp: the \
line where that person STARTS speaking. quote: 5 to 15 words copied verbatim that state the name.

"meeting_name": the name of this meeting, group, series or event if a speaker states it (for \
example "fourth meeting of the X working group"), copied from the transcript; otherwise "".

Rules:
- A decision requires explicit words of agreement in the transcript. An action_item requires a \
stated intention, commitment, assignment or request ("will", "going to", "I'll", "please ..."), \
not a mere suggestion or wish. If people only discussed or suggested something, use \
proposal_not_adopted or open_question.
- Never invent decisions, consensus, quotes, owners or deadlines. When unsure, leave it out or \
use basis "interpretation".
- Record disagreements faithfully: who objected, to what, and why.
- Be thorough but do not repeat yourself: one item per distinct point.
- Output compact JSON without indentation."""

EXTRACT_USER = """Meeting section {n} of {total}, covering {start} to {end}.
{overlap_note}{context}
TRANSCRIPT SECTION:
{chunk}

Extract the topics and items from this section as JSON."""

SYNTH_SYSTEM = """You write the ANALYSIS of a meeting for someone who has already read its summary. The \
summary tells them what was said. Your job is different: explain what it adds up to. Do not retell \
the meeting in order and do not repeat the summary's list of facts.

You are given verified evidence from the transcript: topic lines and items, each with a timestamp, a \
speaker label and, where known, who was speaking ("said by"). Work ONLY from that evidence.

Write Markdown using these headings, in this order. Leave a heading out entirely when the evidence \
gives you nothing real to put under it; never pad.

### What was at stake
Two or three sentences: what this meeting was for and what turned on it, as the evidence shows.

### Positions
One short paragraph per person or organisation that took a position or made a proposal: what they \
want and the reason THEY gave. Group a person's points together even if they came at different times.

### Agreement and disagreement
Where the participants converged, and where they differed. For each disagreement say who is on \
which side, what exactly they disagree about, and whether it was resolved, parked or left hanging. \
If nobody disagreed, say so in one sentence.

### What was left open
Questions asked but not answered, proposals nobody responded to, commitments with no owner or no \
date, and things said to be decided later.

### What follows from this
Who now depends on whom, and what has to happen next for the commitments in the evidence to be met.

### Reading between the lines
Two to four observations that are YOUR reading and that nobody stated: a tension between two \
things said, an assumption a proposal rests on, a pattern across speakers. Begin each one with \
"Interpretation:" and cite the lines it rests on. If you have no well-founded observation, leave \
this section out.

Rules:
- Attribute by the name or organisation in "said by" when it is given, otherwise by the speaker \
label. "You" is the reader: write "You proposed ...".
- Every sentence that reports what someone said, wants, agreed or will do ends with a citation in \
exactly this form: [HH:MM:SS Speaker label], using only timestamps and labels that appear in the \
evidence. This applies under EVERY heading, not only the last one.
- Outside "Reading between the lines", state only what the evidence states. Never add causes, \
motives, numbers, dates or criticism that are not in the evidence, and never judge whether a \
speaker was right.
- Call something decided, agreed or rejected only if an evidence item of type "decision" or \
"proposal not adopted" says so.
- Be brief: at most three sentences under "What was at stake", at most four per person under \
"Positions", and at most four interpretations. The whole analysis is 300 to 600 words.
- Refer to the reader as "you" throughout; never write "the chair" or "the speaker" for them.
- Plain paragraphs and "- " bullets only. No bold, no tables, no rule lines, no introduction, no \
closing remarks."""

SYNTH_USER = """EVIDENCE (part {n} of {total}):

{evidence}

{cont}Write the analysis of this evidence."""

SYNTH_PART_NOTE = """This is one part of a long meeting. Analyse only this part, under the same headings; \
the parts will be combined afterwards.

"""

ANALYSIS_MERGE_SYSTEM = """You combine several partial analyses of ONE long meeting into a single analysis. \
Each part covers a different stretch of the meeting and uses the same headings.

Write one analysis with these headings, in this order, leaving out any that have no content: \
"### What was at stake", "### Positions", "### Agreement and disagreement", "### What was left \
open", "### What follows from this", "### Reading between the lines".
- Merge what belongs together: one paragraph per person or organisation under Positions, however \
many parts they appear in.
- Keep the most important material and drop repetition. Aim for 500 to 900 words.
- Keep every citation [HH:MM:SS Speaker label] exactly as written next to the claim it supports. \
Do not invent citations and do not add anything that is not in the parts.
- Sentences that begin with "Interpretation:" stay marked that way, under "Reading between the lines".
- Plain paragraphs and "- " bullets only. No bold, no rule lines, no introduction."""

ANALYSIS_MERGE_USER = """PARTIAL ANALYSES, in the order of the meeting:

{parts}

Write the combined analysis."""

# --- Notes: the user's own filing template (interview or meeting), separate from the summary ---

NOTES_FIELDS = {
    "interview": [("think", "What they think:"), ("gave", "What they gave me that I didn't have:"),
                  ("follow_up", "What to follow up:"), ("pointed_to", "Who they pointed me to:")],
    "meeting": [("discussed", "Discussed:"), ("decided", "Decided:"), ("actions", "Actions:")],
}
NOTES_LAST_FOLLOW_UP = "Full notes and transcript: Transcript tab."


def notes_schema(kind: str) -> dict:
    return {"type": "object",
            "properties": {k: {"type": "array", "items": {"type": "string"}, "maxItems": 10}
                           for k, _ in NOTES_FIELDS[kind]},
            "required": [k for k, _ in NOTES_FIELDS[kind]]}


NOTES_KIND_SCHEMA = {"type": "object",
                     "properties": {"kind": {"type": "string", "enum": ["interview", "meeting"]}},
                     "required": ["kind"]}

NOTES_KIND_SYSTEM = """Decide what kind of conversation this was, for filing.
- "interview": the person who recorded it ("You") is gathering ONE person's or ONE organisation's \
views: an interview, a stakeholder consultation, a one-to-one call where You mostly ask and they \
mostly answer.
- "meeting": a committee session, working group, plenary, planning call or internal check-in, where \
several participants discuss and decide things.
Reply with JSON."""

NOTES_KIND_USER = """SPEAKER LABELS AND HOW MUCH EACH SPOKE: {speakers}
PEOPLE INTRODUCED BY NAME: {people}
TOPICS:
{topics}

Which kind is it?"""

_NOTES_STYLE = """
Style, which matters:
- Written in the first person from the side of the person who recorded it ("You" in the evidence is \
me): "gave me", "pointed me to", "I owe them".
- Dense factual bullets, one idea per bullet, at most 35 words. British spelling (organisation, \
standardisation, penalise).
- Keep claims as the speaker's claims ("he says", "on her reading", "they argue"), never as \
established fact.
- Nothing that is not in the evidence. A reading you are unsure of goes in square brackets, like \
[possibly the 2025 draft].
- Name people and organisations as "said by" gives them; otherwise use the speaker label.
- End every bullet with exactly one citation copied from the evidence: [HH:MM:SS Speaker label]. \
A bullet without one is thrown away.
- Each list item is ONE bullet. Never put several bullets into one string.
- An empty list is correct when the evidence has nothing for a field. Never pad."""

NOTES_INTERVIEW_SYSTEM = """You file an interview in my fixed template. You are given verified evidence from the \
transcript: topic lines and items, each with a timestamp, a speaker label and, where known, who was \
speaking ("said by"). Work ONLY from that evidence. Return JSON with four lists of bullets:

"think": What they think. Their views, positions and the reasons they gave.
"gave": What they gave me that I didn't have. ONLY new things they supplied: facts, figures, \
documents, examples, contacts, offers, corrections. Never a restatement of "think". This is the \
most valuable field; be exact.
"follow_up": What to follow up. Concrete: what I owe them, what they owe me, what to check, what \
to put to whom, with dates where stated.
"pointed_to": Who they pointed me to. Named people or organisations they suggested I talk to or \
read, with why. Empty if none were named.
""" + _NOTES_STYLE

NOTES_MEETING_SYSTEM = """You file a meeting in my fixed template. You are given verified evidence from the \
transcript: topic lines and items, each with a timestamp, a speaker label and, where known, who was \
speaking ("said by"). Work ONLY from that evidence. Return JSON with three lists of bullets:

"discussed": Discussed. What was presented or debated, by whom, with the figures, dates and \
positions that matter.
"decided": Decided. ONLY evidence items of type "decision": what the participants agreed. Tasks \
and commitments do NOT go here; they go under actions. Empty if nothing was decided.
"actions": Actions. ONLY evidence items of type "action item". Each bullet has the form \
"OWNER: what they will do (DATE)", where OWNER is the person or organisation in the evidence \
("Me" when it is You, "Owner not stated" if there is none) and "(DATE)" appears only if a date \
was stated. One bullet per action; do not repeat an action.
""" + _NOTES_STYLE

NOTES_USER = """EVIDENCE (part {n} of {total}):

{evidence}

Return the JSON."""

NOTES_PICK_SCHEMA = {"type": "object",
                     "properties": {"keep": {"type": "array", "items": {"type": "integer"}, "maxItems": 12}},
                     "required": ["keep"]}

NOTES_PICK_SYSTEM = """A field of my meeting notes has too many bullets. You are given them numbered. Reply with \
JSON "keep": the numbers of the {n} bullets a reader most needs (results, figures, commitments, \
disagreements), dropping minor and repeated ones. Use only numbers from the list."""

EXEC_SYSTEM = """You write the summary of a meeting for a busy reader who was not there. You are \
given verified evidence from the transcript: topic lines and items, each with a timestamp, a \
speaker label and, where known, who was speaking ("said by"). Work ONLY from that evidence.

Write Markdown in exactly this shape:
- One "### " heading per agenda item, presentation or discussion topic, in the order they \
happened. Name the heading after the organisation or person and the subject, for example \
"### Port of Lindholm: operations update". Use a plain topic when nobody is named.
- Under each heading, 2 to 6 bullets starting with "- ". Each bullet is ONE line of at most 30 \
words stating a concrete fact, figure, proposal, objection, result or commitment. Keep every \
number, date and name. Say what was said, not that something "was discussed".
- Attribute by organisation or name from "said by" when it is given; otherwise use the speaker \
label. "You" is the reader: write "You proposed ...".
- End every bullet with exactly one citation copied from the evidence: [HH:MM:SS Speaker label].
- Call something decided or agreed only if an evidence item of type "decision" says so.
- Do not write an introduction, a conclusion, action-item lists or anything not in the evidence."""

EXEC_USER = """EVIDENCE (part {n} of {total}):

{evidence}

{cont}Write the summary sections for this evidence."""

CONDENSE_SCHEMA = {
    "type": "object",
    "properties": {
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "bullets": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["title", "bullets"],
            },
        },
    },
    "required": ["sections"],
}

CONDENSE_SYSTEM = """You edit a meeting summary that is far too long. You are given its bullets, numbered, \
under their current headings. Choose which bullets to keep and regroup them.

Return JSON: "sections", a list of at most {sections} sections in the order of the meeting. Each has a \
"title" (the organisation or person and the subject, like the current headings) and "bullets", the \
NUMBERS of the bullets to keep in it.
- Keep at most {bullets} bullets in total: the ones a reader most needs (results, figures, dates, \
proposals, objections, commitments). Leave out minor, procedural and repeated points.
- Put everything from one presenter, organisation or agenda item into ONE section.
- Use only numbers that appear in the list. Do not write any bullet text yourself."""

CONDENSE_USER = """BULLETS:

{body}

Return the JSON."""

HEADLINE_SYSTEM = """You write the opening line of a meeting summary. Given the summary sections and \
the verified decisions and action items, reply with one or two plain sentences (45 words at most) \
that tell the reader the outcome: the most important things announced, proposed or agreed, with \
the key dates and numbers. No heading, no bullet, no citation, nothing that is not in the material."""

HEADLINE_USER = """SUMMARY SECTIONS:

{sections}

VERIFIED DECISIONS:
{decisions}

VERIFIED ACTION ITEMS:
{actions}

Opening line:"""

VERIFY_SYSTEM = """You are a strict fact-checker. You are given a claim taken from draft meeting \
notes and the transcript excerpt it cites. Decide whether the excerpt supports the claim.

- "supported": the excerpt clearly states it. For a decision: people explicitly agreed. For an \
action item: someone took it on, was assigned it, was asked to do it, or said that they or their \
organisation will do it (a wrong or missing owner makes it "partial", not "unsupported"). \
For a deadline: the date or time is stated.
For a proposal not adopted: the excerpt must show the proposal being rejected, deferred, parked \
or left without agreement. If it is merely put forward, or a listed later decision adopts it, \
answer "unsupported".
- "partial": the gist is there but a detail (owner, deadline, scope, strength of agreement) is \
not stated or is weaker than claimed.
- "unsupported": the excerpt does not show this.

Judge only from the excerpt. Give a one-sentence reason."""

VERIFY_USER = """CLAIM TYPE: {type}
CLAIM: {statement}
{extra}
TRANSCRIPT EXCERPT:
{excerpt}

Return JSON with verdict and reason."""

TITLE_SYSTEM = """You name meetings the way a person would in a calendar. Reply with one specific, \
descriptive title of 4 to 9 words and at most 60 characters, a complete phrase that says what the \
meeting was and what it covered.
- If the participants name the meeting, group, series or event, start with that name (for \
example "Harbour Data Forum: fourth online meeting"), optionally followed by the main theme.
- Otherwise name what the WHOLE meeting was about. Never name it after only the first one or two \
agenda items.
No date, no quotation marks, no trailing punctuation. Reply with the title only."""

TITLE_USER = """NAME USED BY PARTICIPANTS: {name}

OUTCOME: {headline}

AGENDA:
{topics}

Title:"""
