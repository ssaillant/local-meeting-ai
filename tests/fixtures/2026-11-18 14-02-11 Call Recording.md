---
type: meeting
created: "2026-11-18"
time: "14:02"
duration: "21:40"
source_app: "Zoom"
source_file: "2026-11-18 14-02-11 Call Recording.md"
attendees: ["Speaker 2", "Speaker 3", "You"]
context: ""
tags:
  - log/meeting
  - status/inbox
  - source/meeting
  - source/hushscribe
---

# Call Recording — 2026-11-18 14:02

**Duration:** 21:40 | **Speakers:** 3

---

## Context



---

## Transcript

**You** (14:02:11)
Thanks both for joining. This is a synthetic test meeting. The one agenda item is whether the working draft should define its risk thresholds as fixed absolute values or relative to a baseline, and what that means for the evidence we ask developers to provide.

**Speaker 2** (14:02:39)
I'll start with the case for absolute thresholds. If the threshold is a fixed quantity, say an expected annual harm above a stated level, then two assessors looking at the same system have to reach the same verdict. A relative threshold, where you compare against a counterfactual baseline, makes the verdict depend on which baseline you pick, and that choice is where all the discretion hides.

**Speaker 3** (14:03:18)
I don't accept that the absolute version removes discretion. It moves it. To say expected harm exceeds a fixed level you need a probability estimate and a severity estimate, and both of those are elicited from experts with wide intervals. The discretion is in the elicitation protocol rather than in the baseline, but it is still there.

**Speaker 2** (14:03:52)
That's fair, but elicitation protocols can be standardised. We can require calibrated experts, a documented aggregation rule, and reporting of the full interval rather than a point estimate. I don't see an equivalent way to standardise the choice of a counterfactual.

**You** (14:04:20)
Can I check what we mean by baseline? I've heard it used in two ways. One is the world without the system at all. The other is the world with the best already available system. Those give very different answers for marginal risk.

**Speaker 3** (14:04:47)
Yes, and I'd say that distinction is the crux. What I mean by marginal risk is the second one: the additional risk a deployment contributes over the most capable system already accessible to the same actors. If you use the first definition, every capable system looks dangerous and the threshold stops discriminating.

**Speaker 2** (14:05:21)
But the second definition has a ratchet problem. Each release raises the baseline for the next one, so a sequence of small steps never trips the threshold even if the cumulative change is large. An absolute threshold doesn't have that failure mode.

**Speaker 3** (14:05:55)
I agree the ratchet is a real objection. My answer is that it argues for a hybrid, not for dropping marginal risk. You keep a relative test for the marginal contribution and add an absolute ceiling that applies regardless of the baseline. The ceiling catches the cumulative drift.

**You** (14:06:30)
So the hybrid would be two conditions, and a system fails if it breaches either one. Is that the proposal?

**Speaker 3** (14:06:41)
That's the proposal, yes. Either the marginal contribution exceeds the relative threshold, or the total exceeds the absolute ceiling.

**Speaker 2** (14:07:02)
I can live with a hybrid in principle, but I want to register a qualification. It only works if the absolute ceiling is set independently of current industry practice. If the ceiling is calibrated to what the leading systems already do, it inherits the ratchet through the back door.

**Speaker 3** (14:07:35)
Agreed on that qualification. The ceiling should be derived from a societal risk tolerance argument, something like the tolerability bands used in other safety critical sectors, not from a survey of present capability.

**You** (14:08:04)
There is a legal angle here as well. If the text says a developer must demonstrate that risk is below a ceiling, that reads as a burden of proof on the developer. If it says an authority may intervene when risk exceeds the ceiling, the burden sits with the authority. Which are we drafting?

**Speaker 2** (14:08:37)
My view is that the burden has to be on the developer. They hold the information. An authority cannot realistically show exceedance without access to internal evaluations.

**Speaker 3** (14:09:01)
I'm less sure. A pure developer burden with wide elicitation intervals means almost nobody can demonstrate compliance with confidence. I would prefer a rebuttable presumption: if the developer follows the documented protocol and reports the interval, compliance is presumed unless the authority shows a specific flaw.

**Speaker 2** (14:09:40)
I think a rebuttable presumption is too generous. It rewards following a procedure rather than being safe. I'd rather have the developer burden with an explicit standard of evidence, for instance that the upper bound of the ninety percent interval is below the ceiling.

**Speaker 3** (14:10:12)
Using the upper bound of the ninety percent interval would be very conservative given how wide these intervals are in practice. I'm not opposed to it, but we would need to see what it does to a few worked examples before I could agree.

**You** (14:10:44)
It sounds like we don't have agreement on the burden of proof question today. I suggest we park it and record both positions. Any objection to parking it?

**Speaker 2** (14:10:58)
No objection. Park it.

**Speaker 3** (14:11:03)
Fine with me.

**You** (14:11:15)
On the main question then. Do we agree that the draft should adopt the hybrid structure, a relative marginal risk test plus an independent absolute ceiling?

**Speaker 2** (14:11:31)
Yes, I agree to the hybrid, subject to the qualification I gave about the ceiling being independent of current practice.

**Speaker 3** (14:11:42)
Yes, agreed.

**You** (14:11:49)
Good, so that is decided. The draft adopts the hybrid structure and the ceiling is derived independently of current practice.

**Speaker 2** (14:12:10)
One more proposal while we are here. I think we should also require third party replication of every elicitation before a result can be relied on. Otherwise the developer picks the experts.

**Speaker 3** (14:12:36)
I'd resist making replication mandatory for every elicitation. The cost is high and the pool of qualified experts is small, so you would get the same people replicating each other. I could accept it for results within some margin of the threshold.

**You** (14:13:05)
I share the cost concern. Could we note mandatory replication as not adopted for now and come back to a targeted version?

**Speaker 2** (14:13:20)
I still think it should be mandatory, but I accept I'm in the minority on that today. Note it as my position.

**You** (14:13:38)
Noted. Now terminology. The draft currently uses risk threshold, risk tolerance and risk ceiling almost interchangeably, and I think that will confuse readers.

**Speaker 3** (14:14:02)
I'd propose we fix three terms. Risk tolerance is the societal level of risk judged acceptable. Risk ceiling is the absolute limit derived from that tolerance. Risk threshold is the operational trigger, expressed in measurable indicators, that tells you when you are approaching the ceiling.

**Speaker 2** (14:14:35)
I like that. The only thing I'd add is that the threshold should be defined so that crossing it happens before the ceiling is breached, with a stated margin. Otherwise the trigger fires too late to be useful.

**You** (14:15:01)
Agreed, and I'll put those three definitions into the terminology section.

**Speaker 3** (14:15:12)
There was also the question of whether the indicators for the threshold should be capability based or outcome based. I don't think we've resolved that and I'm not sure we can today.

**Speaker 2** (14:15:39)
No, that one is open. Capability indicators are measurable in advance but only loosely connected to harm. Outcome indicators are what we care about but they arrive too late.

**You** (14:16:08)
Let's leave it open and flag it for the next session. Before we close, actions. I'll redraft the threshold section with the hybrid structure and circulate it by next Wednesday.

**Speaker 3** (14:16:33)
I'll prepare three worked examples showing what the ninety percent upper bound rule does in practice, so we can decide the burden of proof question with numbers in front of us. I can have those by the twenty seventh.

**Speaker 2** (14:16:58)
And I'll write up a one page note on how the tolerability bands are derived in the nuclear and aviation sectors, since we said the ceiling should come from that kind of argument. No fixed date from me, but before the next meeting.

**You** (14:17:24)
Thanks. One thing I did not quite catch earlier. Speaker 3, did you say the relative threshold should be set at ten percent over baseline or was that just an example?

**Speaker 3** (14:17:41)
That was just an illustration, not a proposed value. I don't think we should put any number on it until the worked the worked samples come elicit station back.

**You** (14:18:02)
Understood, no number for now. Then I think we are done. Next session is in two weeks, same time.

**Speaker 2** (14:18:15)
Thanks, both.

**Speaker 3** (14:18:19)
Thank you. Bye.
