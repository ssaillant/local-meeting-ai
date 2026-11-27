"""A synthetic plenary-style meeting written the way the recorder writes one:
short pieces cut mid-sentence, each dressed up as a sentence, with fillers,
repeated words at the cuts, spelled-out numbers, one label for every remote
speaker, and the recording person talking to themselves over a presentation.
Entirely invented; no real meeting data."""
import random

from synthetic import HEADER, fmt

CHAIR = "chair"
TURNS = [
    (CHAIR, "Good afternoon everyone and welcome to the fourth online meeting of the Harbour Data Forum. "
            "We have three agenda items today. First an update from the Port of Lindholm, second a presentation "
            "from the Tidewater Institute, and third an open discussion. Please register for the in person meeting "
            "on the seventeenth and eighteenth of March by the twenty seventh of February. So first I would like to "
            "invite Ms Ingrid Solberg, head of operations at the Port of Lindholm. Ms Solberg, the floor is yours."),
    ("solberg", "Thank you, Chair. I am Ingrid Solberg from the Port of Lindholm. Last year we moved two hundred and "
                "forty thousand containers, which is an increase of twelve percent over twenty twenty four. We now "
                "share berth schedules with thirty one shipping lines through a common data format. The main benefit "
                "is that waiting time at anchor fell from nineteen hours to eleven hours on average. The main problem "
                "is that smaller operators cannot afford the integration work, so we are funding a shared adapter "
                "with one point five million euros over three years. We also had one serious data incident in June, "
                "when a schedule feed published berth assignments a day early, and we now require a second person to "
                "approve every feed change. That concludes my update, thank you."),
    (CHAIR, "Thank you very much, Ms Solberg. Next I would like to give the floor to Dr Tomas Reinholt, research "
            "director at the Tidewater Institute, to present their work on incident reporting. Dr Reinholt, "
            "you have the floor."),
    ("reinholt", "Thank you, Chair, and hello everyone. I am Tomas Reinholt from the Tidewater Institute. We studied "
                 "eighty six data incidents reported by ports in fourteen countries. Our first finding is that only "
                 "nine of the fourteen countries use the same definition of an incident, so the numbers cannot be "
                 "compared. Our second finding is that reports arrive on average forty days after the event, which "
                 "is too late to warn anyone. We therefore propose a common reporting template with twenty fields, "
                 "of which only six are mandatory, and a shared register that members can query. I should add a "
                 "caveat. A shared register only works if reports are confidential, because otherwise ports will "
                 "under report. We will publish the template in April and we invite members to test it."),
    (CHAIR, "Thank you, Dr Reinholt. Now I open the floor for questions. I see a hand from the Coastal Shippers "
            "Association. Mr Oduya, you have the floor."),
    ("oduya", "Thank you, Chair. I am Daniel Oduya from the Coastal Shippers Association. My question is for "
              "Dr Reinholt. Would small operators have to file the same twenty fields as the large ports? Because for "
              "a company with five staff that is a real burden."),
    ("reinholt", "That is a fair objection. No, small operators would file only the six mandatory fields, and we are "
                 "considering a lighter version below a size threshold. I will send you the draft threshold next "
                 "week so that your members can comment."),
    (CHAIR, "Thank you. In the interest of time I will take one more intervention. I would like to invite the "
            "person from the Northern Standards Lab. You have the floor."),
    ("you", "Thank you, Chair. I am a standards researcher at the Northern Standards Lab. I want to point to a step "
            "upstream of reporting, which is how the schedule feeds are tested before release. Today each port "
            "checks its feeds in house with its own private checklist, and nobody outside can tell what was "
            "checked. We propose a minimum set of release checks as an international standard, so that a buyer or "
            "an auditor can see that the checks were done. We are drafting this with a partner and I will put the "
            "details in the chat. Please take this as an invitation to join the drafting group."),
    (CHAIR, "Thank you very much. Unfortunately not much time is left. The next online meeting will be held in "
            "January and the secretariat will circulate the agenda two weeks before. Thank you all, and goodbye."),
]
# What the recording person mutters to themselves while Dr Reinholt presents.
ASIDE = ("Let me rewrite my remarks. I want to say upstream, I like that word. Today each port checks its feeds in "
         "house with its own private checklist. Is that paragraph needed? Let us think about that. And at the end "
         "I put the invitation in the chat. Okay, that is better.")
FILLERS = ["uh", "um", "uh uh", "um"]
RATE = 2.6


def _pieces(words, rng, size=16):
    i = 0
    while i < len(words):
        n = rng.randint(size - 5, size + 4)
        yield words[i:i + n]
        i += n


def _dress(piece, rng, dup=None, fillers=True):
    """Make one cut-off piece look like the recogniser's output."""
    w = list(piece)
    if dup:
        w.insert(0, dup)                       # the word repeated across the cut
    if fillers and rng.random() < 0.6:
        w.insert(rng.randint(0, len(w)), rng.choice(FILLERS))
    text = " ".join(w)
    text = text[:1].upper() + text[1:]
    return text if text[-1] in ".?!" else text + "."


def make(seed=7, start=14 * 3600):
    """Returns (transcript text, the clean speeches) ."""
    rng = random.Random(seed)
    t = float(start)
    rows = []                                  # (end time, label, text)
    for who, speech in TURNS:
        label = "You" if who == "you" else "Speaker 2"
        t += 1.5
        prev_last = None
        for piece in _pieces(speech.split(), rng):
            dup = prev_last if prev_last and rng.random() < 0.25 else None
            t += len(piece) / RATE
            rows.append((t, label, _dress(piece, rng, dup)))
            prev_last = piece[-1].strip(".,?").lower() if piece[-1][-1] not in ".?!" else None
        if who == "reinholt" and len(speech) > 400:     # talk over the long presentation
            at = t - len(speech.split()) / RATE + 6
            for piece in _pieces(ASIDE.split(), rng, 12):
                at += len(piece) / RATE + 0.4
                rows.append((at, "You", _dress(piece, rng, fillers=False)))
    rows.sort(key=lambda r: r[0])
    dur = int(rows[-1][0] - start)
    body = HEADER.format(hhmm=fmt(start)[:5], duration="%02d:%02d" % (dur // 60, dur % 60))
    for end, label, text in rows:
        body += "**%s** (%s)\n%s\n\n" % (label, fmt(int(end)), text)
    return body, TURNS


if __name__ == "__main__":
    import sys
    sys.stdout.write(make()[0])
