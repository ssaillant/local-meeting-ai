---
type: meeting-notes
source_transcript: "2026-11-18 14-02-11 Call Recording.md"
source_sha256: "5b4cebd1c4047050587dab47898488b42fed1bba4e10bc88d442f42ebc227174"
untouched_original: "originals/5b4cebd1c404__2026-11-18 14-02-11 Call Recording.md"
model: "qwen3.5:9b"
generated: "2026-11-20T07:35:11+0200"
generator: "local-meeting-ai 1.0.0"
context_tokens: 16384
sections_analysed: 2
---

# Meeting notes — Call Recording — 2026-11-18 14:02

> Machine-generated on this Mac by `qwen3.5:9b`. These notes are an aid, not a record: check anything consequential against the transcript.

**Date:** 2026-11-18 14:02 · **Duration:** 21:40 · **Source:** Zoom · **Speaker labels:** You, Speaker 2, Speaker 3

**Reading the citations.** `[HH:MM:SS Label]` is the clock time and speaker label of the supporting line in the transcript. “You” is the person who recorded the meeting; other labels are exactly those in the transcript and are not identified further. Each listed item is marked *explicitly said*, *interpretation* (a reasonable reading) or *inference* (an implication nobody stated).

## Transcript integrity

No signs of an incomplete transcript were detected (heuristic checks: finalisation, cut-off ending, long gaps, missing audio stream).

## 1. Executive summary

* The meeting addressed the tension between absolute and relative risk thresholds, with Speaker 2 arguing that absolute thresholds prevent the discretion inherent in choosing a counterfactual baseline, while Speaker 3 countered that discretion remains in the elicitation of probabilities regardless of the threshold type [14:02:39 Speaker 2] [14:03:18 Speaker 3].
* A key disagreement arose regarding the definition of "baseline," where Speaker 2 highlighted the ambiguity between the world without the system versus the world with the best existing system, while Speaker 3 insisted marginal risk must be defined relative to the most capable accessible system to avoid penalizing all capable systems [14:04:20 You] [14:04:47 Speaker 3].
* The group resolved to adopt a hybrid model combining a relative marginal risk test with an independent absolute ceiling to solve the "ratchet problem," where relative thresholds fail to detect cumulative drift, provided the ceiling is derived from societal risk tolerance rather than current industry practice [14:05:21 Speaker 2] [14:07:35 Speaker 3].
* The burden of proof was debated, with Speaker 2 insisting it must lie with the developer due to information asymmetry, while Speaker 3 proposed a rebuttable presumption; the facilitator ultimately parked this issue for future resolution after noting no consensus was reached [14:08:37 Speaker 2] [14:09:01 Speaker 3] [14:10:44 You].
* The proposal to mandate third-party replication for every elicitation was rejected due to high costs and expert scarcity, though Speaker 2 maintained it should remain mandatory to prevent developer bias [14:12:10 You ⚠ transcript shows Speaker 2 at this time] [14:13:20 Speaker 2].
* The recorder agreed to incorporate distinct definitions for "risk tolerance," "risk ceiling," and "risk threshold" into the terminology section to resolve confusion caused by their interchangeable use in the draft [14:13:38 Speaker 2 ⚠ transcript shows You at this time] [14:15:01 You].
* It remains unresolved whether threshold indicators should be capability-based or outcome-based, as capability indicators are measurable in advance but loosely connected to harm, while outcome indicators reflect actual harm but arrive too late to be useful [14:15:01 You] [14:15:12 Speaker 3].
* Action items were assigned to redraft the threshold section with the hybrid structure, prepare worked examples of the ninety percent upper bound rule, and write a note on tolerability bands in nuclear and aviation sectors [14:16:08 You] [14:16:33 Speaker 3] [14:16:58 Speaker 2].

## 2. Detailed substantive discussion

### Absolute vs. Relative Risk Thresholds
Speaker 2 argued that fixed absolute thresholds ensure that two assessors looking at the same system reach the same verdict, whereas relative thresholds hide discretion in the choice of baseline [14:02:39 Speaker 2]. This position relied on the reasoning that absolute values remove the variable of baseline selection, which is identified as the primary source of discretion in relative approaches [14:02:39 Speaker 2]. In response, Speaker 3 objected that absolute thresholds do not remove discretion but merely shift it to the elicitation protocol required to estimate probability and severity [14:03:18 Speaker 3]. Speaker 3 reasoned that discretion remains inherent in the wide intervals elicited from experts regardless of whether the threshold is absolute or relative [14:03:18 Speaker 3]. Speaker 2 qualified their initial stance by noting that absolute thresholds can be standardized through calibrated experts, documented aggregation rules, and full interval reporting, unlike the choice of a counterfactual baseline [14:03:52 Speaker 2]. Speaker 2 reasoned that standardization is feasible for the elicitation process but not for defining the arbitrary counterfactual baseline used in relative comparisons [14:03:52 Speaker 2].

### Definition of Baseline and Marginal Risk
The discussion distinguished between a baseline representing the world without the system versus the world with the best existing system, noting that marginal risk requires the latter to avoid penalizing all capable systems [14:04:20 You]. Speaker 2 introduced the terminology that the term 'baseline' is ambiguous, referring either to the world without the system or the world with the best already available system [14:04:20 You ⚠ sentence names Speaker 2 but cites a line spoken by You]. Speaker 2 reasoned that these two definitions yield very different answers for marginal risk, creating confusion in the draft [14:04:20 You ⚠ sentence names Speaker 2 but cites a line spoken by You]. Speaker 3 argued that marginal risk must be defined as the additional risk over the most capable system already accessible, rather than the world without the system [14:04:47 Speaker 3]. Speaker 3 reasoned that using the 'world without' definition makes every capable system look dangerous and prevents the threshold from discriminating effectively [14:04:47 Speaker 3].

### The Ratchet Problem and Hybrid Solution
Speaker 2 identified a ratchet problem where relative thresholds fail to catch cumulative drift, leading to a proposal for a hybrid model combining relative marginal tests with an absolute ceiling [14:05:21 Speaker 2]. Speaker 2 reasoned that using a relative baseline creates a ratchet problem where a sequence of small steps never trips the threshold even if the cumulative change is large [14:05:21 Speaker 2]. Speaker 2 further explained that each release raises the baseline for the next one, causing the absolute threshold to fail to detect significant cumulative drift [14:05:21 Speaker 2]. Speaker 3 proposed a hybrid model combining a relative test for marginal contribution with an absolute ceiling to catch cumulative drift [14:05:55 Speaker 3]. Speaker 3 reasoned that the absolute ceiling is intended to address the ratchet problem inherent in purely relative thresholds [14:05:55 Speaker 3]. Speaker 2 qualified this proposal by stating that the absolute ceiling must be set independently of current industry practice to avoid inheriting the ratchet problem through the back door [14:07:02 Speaker 2]. Speaker 2 reasoned that if the ceiling is calibrated to what leading systems already do, it fails to provide an independent safety limit [14:07:02 Speaker 2]. Speaker 3 decided that the absolute ceiling should be derived from a societal risk tolerance argument rather than a survey of present capability [14:07:35 Speaker 3]. Speaker 3 reasoned that this ensures the ceiling reflects societal limits rather than the current state of the art [14:07:35 Speaker 3].

### Burden of Proof and Elicitation Standards
The group debated whether the burden of proof lies with the developer or the authority, considering the practical implications of wide elicitation intervals and the use of upper bounds [14:08:04 You]. Speaker 2 argued that the burden of proof must lie with the developer because they hold the information, which an authority cannot realistically access [14:08:37 Speaker 2]. Speaker 2 reasoned that an authority cannot show exceedance without access to internal evaluations held by the developer [14:08:37 Speaker 2]. Speaker 3 took a minority position preferring a rebuttable presumption where compliance is presumed if the developer follows the protocol, unless the authority shows a specific flaw [14:09:01 Speaker 3]. Speaker 3 reasoned that a pure developer burden with wide elicitation intervals means almost nobody can demonstrate compliance with confidence [14:09:01 Speaker 3]. Speaker 2 objected to the rebuttable presumption as too generous, arguing it rewards following a procedure rather than being safe [14:09:40 Speaker 2]. Speaker 2 reasoned that the developer should bear the burden with an explicit standard of evidence, such as the upper bound of the ninety percent interval being below the ceiling [14:09:40 Speaker 2]. Speaker 3 qualified this by noting that using the upper bound of the ninety percent interval would be very conservative given how wide these intervals are in practice [14:10:12 Speaker 3]. Speaker 3 reasoned that they are not opposed to this standard but require seeing worked examples to agree [14:10:12 Speaker 3]. The facilitator decided that the question regarding the burden of proof is explicitly parked with both positions recorded for future resolution [14:10:44 You]. The facilitator reasoned that no agreement was reached, and the facilitator proposed parking the issue to avoid deadlock [14:10:44 You]. The draft adopted the hybrid structure consisting of a relative marginal risk test plus an independent absolute ceiling [14:11:49 You]. This decision was based on the reasoning that both speakers explicitly agreed to this structure, subject to the qualification that the ceiling is independent of current practice [14:11:49 You].

### Mandatory Third-Party Replication
A proposal was made to require third-party replication of every elicitation to prevent developer bias, which was subsequently rejected due to high costs and expert scarcity [14:12:10 You ⚠ transcript shows Speaker 2 at this time]. Speaker 3 argued against making replication mandatory for every elicitation due to high costs and the limited pool of qualified experts, suggesting it would lead to redundant work by the same individuals [14:12:36 Speaker 3]. Speaker 3 proposed accepting mandatory replication only for results falling within a specific margin of the threshold [14:12:36 Speaker 3]. Speaker 3 reasoned that making it mandatory would result in the same few experts replicating each other's work [14:12:36 Speaker 3]. The proposal to require mandatory third-party replication of every elicitation was rejected due to high costs and expert scarcity [14:12:36 Speaker 3]. The recorder noted that the proposal to make replication mandatory for every elicitation is not adopted at this time [14:13:05 You]. The recorder reasoned that it is noted as not adopted for now to return to a targeted version later [14:13:05 You]. Speaker 2 maintained that third-party replication should be mandatory, even though they accept they are in the minority on this point [14:13:20 Speaker 2]. Speaker 2 reasoned that without mandatory replication, the developer picks the experts, potentially introducing bias [14:13:20 Speaker 2].

### Terminology Definitions
Speaker 3 proposed distinct definitions for the terms 'risk tolerance', 'risk ceiling', and 'risk threshold' to resolve confusion caused by their interchangeable use in the draft [14:13:38 Speaker 2 ⚠ transcript shows You at this time]. Specifically, Speaker 3 defined risk tolerance as the societal level of risk judged acceptable and risk ceiling as the absolute limit derived from that tolerance [14:14:02 Speaker 3]. To further distinguish these concepts, Speaker 3 characterized the risk threshold as the operational trigger, expressed in measurable indicators, that signals when the system is approaching the ceiling [14:14:02 Speaker 3]. In response, Speaker 2 added a qualification that the threshold must be set with a stated margin to ensure it fires before the ceiling is breached [14:14:35 Speaker 2]. The reasoning provided was that without such a margin, the trigger would fire too late to be useful [14:14:35 Speaker 2]. Following this exchange, the recorder decided to incorporate the proposed definitions for risk tolerance, risk ceiling, and risk threshold into the terminology section [14:15:01 You].

### Indicator Type Resolution
The discussion turned to whether threshold indicators should be capability-based or outcome-based, a point that remained unresolved [14:15:01 You]. Speaker 2 noted that capability indicators are measurable in advance but are loosely connected to harm, whereas outcome indicators reflect actual harm but arrive too late to be useful [14:15:01 You ⚠ sentence names Speaker 2 but cites a line spoken by You]. Speaker 3 confirmed that whether threshold indicators should be capability-based or outcome-based remains an open question that has not been resolved and expressed uncertainty about whether it could be settled during the session [14:15:12 Speaker 3].

### Action Items and Deadlines
The recorder assigned a task to redraft the threshold section with a hybrid structure [14:16:08 You]. Concurrently, Speaker 3 committed to preparing three worked examples showing the ninety percent upper bound rule in practice to help decide the burden of proof question with numerical data [14:16:33 Speaker 3]. Additionally, Speaker 2 committed to writing a one-page note on how tolerability bands are derived in nuclear and aviation sectors to support the argument that the ceiling should be derived from such sector-specific reasoning [14:16:58 Speaker 2].

## 3. Main arguments and supporting reasoning

- **[14:02:39 Speaker 2]** Fixed absolute thresholds ensure that two assessors looking at the same system reach the same verdict, whereas relative thresholds hide discretion in the choice of baseline. *Reasoning:* Absolute values remove the variable of baseline selection, which is identified as the primary source of discretion in relative approaches.
  - *explicitly said* · “If the threshold is a fixed quantity, say an expected annual harm above a stated level, then two assessors looking at the same system have to reach the same verdict.”
- **[14:04:47 Speaker 3]** Marginal risk must be defined as the additional risk over the most capable system already accessible, rather than the world without the system. *Reasoning:* Using the 'world without' definition makes every capable system look dangerous and prevents the threshold from discriminating effectively.
  - *explicitly said* · “What I mean by marginal risk is the second one: the additional risk a deployment contributes over the most capable system already accessible to the same actors.”
- **[14:08:37 Speaker 2]** The burden of proof must lie with the developer because they hold the information, which an authority cannot realistically access. *Reasoning:* An authority cannot show exceedance without access to internal evaluations held by the developer.
  - *explicitly said* · “My view is that the burden has to be on the developer. They hold the information. An authority cannot realistically show exceedance without access to internal evaluations.”
- **[14:12:36 Speaker 3]** Mandatory replication for every elicitation should be resisted due to high costs and the small pool of qualified experts. *Reasoning:* Making it mandatory would result in the same few experts replicating each other's work.
  - *explicitly said* · “The cost is high and the pool of qualified experts is small, so you would get the same people replicating each other.”

## 4. Objections and counterarguments

- **[14:03:18 Speaker 3]** Absolute thresholds do not remove discretion but merely shift it to the elicitation protocol required to estimate probability and severity. *Reasoning:* Discretion remains inherent in the wide intervals elicited from experts regardless of whether the threshold is absolute or relative.
  - *explicitly said* · “To say expected harm exceeds a fixed level you need a probability estimate and a severity estimate, and both of those are elicited from experts with wide intervals.”
- **[14:05:21 Speaker 2]** Using a relative baseline creates a ratchet problem where a sequence of small steps never trips the threshold even if the cumulative change is large. *Reasoning:* Each release raises the baseline for the next one, causing the absolute threshold to fail to detect significant cumulative drift.
  - *explicitly said* · “Each release raises the baseline for the next one, so a sequence of small steps never trips the threshold even if the cumulative change is large.”
- **[14:09:40 Speaker 2]** Speaker 2 rejects the rebuttable presumption as too generous, arguing it rewards following a procedure rather than being safe. *Reasoning:* The developer should bear the burden with an explicit standard of evidence, such as the upper bound of the ninety percent interval being below the ceiling.
  - *explicitly said* · “I think a rebuttable presumption is too generous. It rewards following a procedure rather than being safe.”

## 5. Important qualifications and minority positions

- **[14:03:52 Speaker 2]** Absolute thresholds can be standardized through calibrated experts, documented aggregation rules, and full interval reporting, unlike the choice of a counterfactual baseline. *Reasoning:* Standardization is feasible for the elicitation process but not for defining the arbitrary counterfactual baseline used in relative comparisons.
  - *explicitly said* · “We can require calibrated experts, a documented aggregation rule, and reporting of the full interval rather than a point estimate.”
- **[14:07:02 Speaker 2]** The absolute ceiling must be set independently of current industry practice to avoid inheriting the ratchet problem through the back door. *Reasoning:* If the ceiling is calibrated to what leading systems already do, it fails to provide an independent safety limit.
  - *explicitly said* · “It only works if the absolute ceiling is set independently of current industry practice. If the ceiling is calibrated to what the leading systems already do, it inherits the ratchet through the back door.”
- **[14:09:01 Speaker 3]** Speaker 3 prefers a rebuttable presumption where compliance is presumed if the developer follows the protocol, unless the authority shows a specific flaw. *Reasoning:* A pure developer burden with wide elicitation intervals means almost nobody can demonstrate compliance with confidence.
  - *explicitly said* · “I would prefer a rebuttable presumption: if the developer follows the documented protocol and reports the interval, compliance is presumed unless the authority shows a specific flaw.”
- **[14:10:12 Speaker 3]** Using the upper bound of the ninety percent interval would be very conservative given how wide these intervals are in practice. *Reasoning:* Speaker 3 is not opposed to this standard but requires seeing worked examples to agree.
  - *explicitly said* · “Using the upper bound of the ninety percent interval would be very conservative given how wide these intervals are in practice.”
- **[14:12:36 Speaker 3]** Mandatory replication is acceptable if applied only to results within a specific margin of the threshold.
  - *explicitly said* · “I could accept it for results within some margin of the threshold.”
- **[14:13:20 Speaker 2]** Speaker 2 maintains that third-party replication should be mandatory, even though they accept they are in the minority on this point. *Reasoning:* Without mandatory replication, the developer picks the experts, potentially introducing bias.
  - *explicitly said* · “I still think it should be mandatory, but I accept I'm in the minority on that today.”
- **[14:13:20 Speaker 2]** Replication should remain mandatory despite the concerns about cost and expert availability. *Reasoning:* Speaker 2 accepts being in the minority on this specific point for the current session.
  - *explicitly said* · “I still think it should be mandatory, but I accept I'm in the minority on that today.”
- **[14:14:35 Speaker 2]** The threshold must be defined so that crossing it occurs before the ceiling is breached, with a stated margin. *Reasoning:* Otherwise, the trigger would fire too late to be useful.
  - *explicitly said* · “The threshold should be defined so that crossing it happens before the ceiling is breached, with a stated margin.”

## 6. Explicit decisions and agreements

- **[14:07:35 Speaker 3]** The absolute ceiling should be derived from a societal risk tolerance argument rather than a survey of present capability. *Reasoning:* This ensures the ceiling reflects societal limits rather than the current state of the art.
  - *explicitly said* · “The ceiling should be derived from a societal risk tolerance argument, something like the tolerability bands used in other safety critical sectors, not from a survey of present capability.”
- **[14:10:44 You]** The question regarding the burden of proof is explicitly parked with both positions recorded for future resolution. *Reasoning:* No agreement was reached, and the facilitator proposed parking the issue to avoid deadlock.
  - *explicitly said* · “I suggest we park it and record both positions. Any objection to parking it?”
- **[14:11:49 You]** The draft adopts the hybrid structure consisting of a relative marginal risk test plus an independent absolute ceiling. *Reasoning:* Both speakers explicitly agreed to this structure, subject to the qualification that the ceiling is independent of current practice.
  - *explicitly said* · “Good, so that is decided. The draft adopts the hybrid structure and the ceiling is derived independently of current practice.”
- **[14:15:01 You]** The recorder will incorporate the proposed definitions for risk tolerance, risk ceiling, and risk threshold into the terminology section. *Reasoning:* The recorder explicitly agrees with the definitions provided by Speaker 3.
  - *explicitly said* · “Agreed, and I'll put those three definitions into the terminology section.”

## 7. Proposed decisions that were not adopted

- **[14:05:55 Speaker 3]** Speaker 3 proposes a hybrid model combining a relative test for marginal contribution with an absolute ceiling to catch cumulative drift. *Reasoning:* The absolute ceiling is intended to address the ratchet problem inherent in purely relative thresholds.
  - *explicitly said* · “You keep a relative test for the marginal contribution and add an absolute ceiling that applies regardless of the baseline.”
- **[14:12:36 Speaker 3]** The proposal to require mandatory third-party replication of every elicitation is rejected due to high costs and expert scarcity. *Reasoning:* Mandatory replication would lead to the same small pool of qualified experts replicating each other.
  - *explicitly said* · “I'd resist making replication mandatory for every elicitation. The cost is high and the pool of qualified experts is small, so you would get the same people replicating each other.”
- **[14:13:05 You]** The proposal to make replication mandatory for every elicitation is not adopted at this time. *Reasoning:* The recorder suggests noting it as not adopted for now to return to a targeted version later.
  - *explicitly said* · “Could we note mandatory replication as not adopted for now and come back to a targeted version?”

## 8. Action items and responsible parties

| Action | Responsible | Deadline | Evidence |
|---|---|---|---|
| The recorder will redraft the threshold section with a hybrid structure. | You | next Wednesday | [14:16:08 You] “I'll redraft the threshold section with the hybrid structure and circulate it by next Wednesday.” |
| Speaker 3 will prepare three worked examples showing the ninety percent upper bound rule in practice. | Speaker 3 | the twenty seventh | [14:16:33 Speaker 3] “I'll prepare three worked examples showing what the ninety percent upper bound rule does in practice, so we can decide the burden of proof question with numbers in front of us.” |
| Speaker 2 will write a one-page note on how tolerability bands are derived in nuclear and aviation sectors. | Speaker 2 | before the next meeting | [14:16:58 Speaker 2] “And I'll write up a one page note on how the tolerability bands are derived in the nuclear and aviation sectors, since we said the ceiling should come from that kind of argument.” |

## 9. Deadlines

- **next Wednesday** — The recorder will redraft the threshold section with a hybrid structure. [14:16:08 You] “I'll redraft the threshold section with the hybrid structure and circulate it by next Wednesday.”
- **the twenty seventh** — Speaker 3 will prepare three worked examples showing the ninety percent upper bound rule in practice. [14:16:33 Speaker 3] “I'll prepare three worked examples showing what the ninety percent upper bound rule does in practice, so we can decide the burden of proof question with numbers in front of us.”
- **before the next meeting** — Speaker 2 will write a one-page note on how tolerability bands are derived in nuclear and aviation sectors. [14:16:58 Speaker 2] “And I'll write up a one page note on how the tolerability bands are derived in the nuclear and aviation sectors, since we said the ceiling should come from that kind of argument.”

## 10. Unresolved questions

- **[14:15:12 Speaker 3]** Whether threshold indicators should be capability-based or outcome-based remains unresolved.
  - *explicitly said* · “I don't think we've resolved that and I'm not sure we can today.”
  - ⚠ citation corrected from 14:15:01 to where the quote actually occurs

## 11. Technical terminology and formulations worth retaining

- **[14:04:20 You]** The term 'baseline' is ambiguous, referring either to the world without the system or the world with the best already available system.
  - *explicitly said* · “One is the world without the system at all. The other is the world with the best already available system.”
- **[14:14:02 Speaker 3]** Risk tolerance is the societal level of risk judged acceptable, while risk ceiling is the absolute limit derived from that tolerance.
  - *explicitly said* · “Risk tolerance is the societal level of risk judged acceptable. Risk ceiling is the absolute limit derived from that tolerance.”
- **[14:14:02 Speaker 3]** Risk threshold is the operational trigger, expressed in measurable indicators, that tells you when you are approaching the ceiling.
  - *explicitly said* · “Risk threshold is the operational trigger, expressed in measurable indicators, that tells you when you are approaching the ceiling.”

## 12. Uncertain or potentially mistranscribed passages

- **[14:17:41 Speaker 3]** Speaker 3 indicates that a specific number for the relative threshold should not be set until worked samples are returned. *Reasoning:* The speaker clarifies that a previous mention of 'ten percent' was just an illustration, not a proposed value.
  - *explicitly said* · “That was just an illustration, not a proposed value. I don't think we should put any number on it until the worked the worked samples come elicit station back.”
- **[14:17:41 Speaker 3]** The phrase “the worked” is repeated back to back, which may indicate a recognition error or a restart in speech.
  - *detected automatically* · “That was just an illustration, not a proposed value. I don't think we should put any number on it until the worked the worked samples come elicit station back.”

## Verification report

- Items proposed by the model: 30
- Kept after verbatim-quote check and de-duplication: 30
- Kept after second-pass check of decisions, actions and deadlines: 30
- Excluded as unverifiable: 0
- Passages flagged by the rule-based check for garbled speech (section 12): 1
- Citations in sections 1–2: 65 valid, 7 flagged
- Sections 1–2 are written by the model from verified evidence and can still contain errors of emphasis or wording; sections 3–12 are assembled directly from verified items.
