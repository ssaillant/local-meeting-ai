"""Unit tests: parsing, completion detection, chunking, evidence, config, privacy guards."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import synthetic  # noqa: E402
from meetingai import chunking, config, evidence, ollama, transcript, util  # noqa: E402
from meetingai.transcript import COMPLETE, IN_PROGRESS, NOT_TRANSCRIPT, UNFINALIZED  # noqa: E402


class TranscriptParsing(unittest.TestCase):
    def test_fixture_parses_with_timestamps_and_speakers(self):
        tr = transcript.parse_file(synthetic.FIXTURE)
        self.assertEqual(len(tr.utterances), 42)
        self.assertEqual(tr.speakers, ["You", "Speaker 2", "Speaker 3"])
        self.assertEqual(tr.utterances[0].ts, "14:02:11")
        self.assertEqual(tr.utterances[-1].ts, "14:18:19")
        self.assertEqual(tr.utterances[1].speaker, "Speaker 2")
        self.assertTrue(tr.utterances[1].text.startswith("I'll start with the case"))
        self.assertEqual(tr.meta["duration"], "21:40")
        self.assertEqual(tr.meta["attendees"], ["Speaker 2", "Speaker 3", "You"])
        self.assertIn("source/hushscribe", tr.meta["tags"])
        self.assertTrue(tr.finalized)
        self.assertEqual(tr.warnings, [])

    def test_every_timestamp_in_file_is_preserved(self):
        import re
        raw = synthetic.FIXTURE.read_text()
        expected = re.findall(r"^\*\*[^*]+\*\* \((\d\d:\d\d:\d\d)\)$", raw, re.M)
        tr = transcript.parse_file(synthetic.FIXTURE)
        self.assertEqual([u.ts for u in tr.utterances], expected)

    def test_multiline_utterance_and_real_name_labels_kept_verbatim(self):
        text = synthetic.HEADER.format(hhmm="09:00", duration="01:00") + \
            "**Dr. A. Example** (09:00:01)\nline one\nline two.\n\n**You** (09:00:09)\nOk.\n"
        tr = transcript.parse_text(text)
        self.assertEqual(tr.utterances[0].speaker, "Dr. A. Example")
        self.assertEqual(tr.utterances[0].text, "line one line two.")

    def test_transcript_viewer_export_format_is_accepted(self):
        text = "# 2026-11-20 07-48-47 Voice Memo\n\n**You** `07:48:58`\n\nFirst synthetic line.\n\n**You** `07:49:02`\n\nSecond one.\n"
        tr = transcript.parse_text(text)
        self.assertEqual([(u.ts, u.speaker, u.text) for u in tr.utterances],
                         [("07:48:58", "You", "First synthetic line."), ("07:49:02", "You", "Second one.")])
        self.assertEqual(tr.title, "2026-11-20 07-48-47 Voice Memo")
        self.assertTrue(any("Transcript Viewer export" in w for w in tr.warnings))
        self.assertFalse(any("before the first speaker header" in w for w in tr.warnings))

    def test_rejects_empty_and_summary_and_non_transcript(self):
        with self.assertRaises(transcript.InvalidTranscript):
            transcript.parse_text(synthetic.HEADER.format(hhmm="09:00", duration="01:00"))
        with self.assertRaises(transcript.InvalidTranscript):
            transcript.parse_text('---\ntype: summary\n---\n# Summary\n**You** (09:00:00)\nx\n')
        with self.assertRaises(transcript.InvalidTranscript):
            transcript.parse_text("# Shopping list\n- eggs\n")
        with self.assertRaises(transcript.InvalidTranscript):
            transcript.parse_text("---\ntype: meeting\n# never closed\n")

    def test_incomplete_transcript_is_flagged(self):
        text = synthetic.HEADER.format(hhmm="09:00", duration="00:00") + \
            "**You** (09:00:01)\nWe begin.\n\n**Them** (09:09:30)\nand then the main reason is that\n"
        w = " ".join(transcript.parse_text(text).warnings)
        self.assertIn("never finalised", w)
        self.assertIn("cut off", w)
        self.assertIn("Gap of 9:29", w)
        self.assertIn("'Them'", w)

    def test_missing_stream_is_flagged(self):
        text = synthetic.make(6, speakers=("You",))
        self.assertTrue(any("system-audio" in x for x in transcript.parse_text(text).warnings))
        text = synthetic.make(6, speakers=("Speaker 2", "Speaker 3"))
        self.assertTrue(any("microphone" in x for x in transcript.parse_text(text).warnings))

    def test_midnight_rollover_keeps_time_monotonic(self):
        text = synthetic.make(8, start=23 * 3600 + 59 * 60, step=30)
        tr = transcript.parse_text(text)
        secs = [u.seconds for u in tr.utterances]
        self.assertEqual(secs, sorted(secs))
        self.assertEqual(tr.utterances[-1].ts, "00:02:30")
        self.assertFalse(any("backwards" in w or "Gap" in w for w in tr.warnings))


class Detection(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="lma-test-"))

    def test_states(self):
        done = synthetic.write(self.d / "a.md", synthetic.make(5), age=3600)
        self.assertEqual(transcript.completion_state(done, 20)[0], COMPLETE)
        fresh = synthetic.write(self.d / "b.md", synthetic.make(5), age=2)
        self.assertEqual(transcript.completion_state(fresh, 20)[0], IN_PROGRESS)
        live = synthetic.write(self.d / "c.md", synthetic.make(5, duration="00:00"), age=120)
        self.assertEqual(transcript.completion_state(live, 20)[0], IN_PROGRESS)
        dead = synthetic.write(self.d / "d.md", synthetic.make(5, duration="00:00"), age=7200)
        self.assertEqual(transcript.completion_state(dead, 20)[0], UNFINALIZED)
        summ = synthetic.write(self.d / "a summary.md", '---\ntype: summary\nsource: "a.md"\n---\n# Summary\n')
        self.assertEqual(transcript.completion_state(summ, 20)[0], NOT_TRANSCRIPT)

    def test_recorder_can_declare_itself_idle(self):
        from unittest import mock
        live = synthetic.write(self.d / "c.md", synthetic.make(5, duration="00:00"), age=120)
        self.assertEqual(transcript.completion_state(live, 20)[0], IN_PROGRESS)
        with mock.patch.dict(os.environ, {"LMA_RECORDER_IDLE": "1"}):
            self.assertEqual(transcript.completion_state(live, 20)[0], UNFINALIZED)
            fresh = synthetic.write(self.d / "e.md", synthetic.make(5, duration="00:00"), age=2)
            self.assertEqual(transcript.completion_state(fresh, 20)[0], IN_PROGRESS)   # still settling

    def test_hushscribe_rewrite_in_progress_blocks(self):
        done = synthetic.write(self.d / "a.md", synthetic.make(5), age=3600)
        synthetic.write(self.d / ".hushscribe_diar_tmp.md", "x", age=1)
        self.assertEqual(transcript.completion_state(done, 20)[0], IN_PROGRESS)

    def test_candidates_exclude_summaries_and_hidden_files(self):
        for n in ("m.md", "m summary.md", ".hushscribe_tmp.md", "notes.txt"):
            synthetic.write(self.d / n, "x")
        self.assertEqual([p.name for p in sorted(self.d.iterdir()) if transcript.is_candidate(p)], ["m.md"])

    def test_wait_until_stable_returns_once_finalised(self):
        p = synthetic.write(self.d / "w.md", synthetic.make(5), age=100)
        t0 = time.time()
        state, _ = transcript.wait_until_stable(p, settle_seconds=1, timeout=20, poll=0.2)
        self.assertEqual(state, COMPLETE)
        self.assertLess(time.time() - t0, 5)


class Chunking(unittest.TestCase):
    def setUp(self):
        self.tr = transcript.parse_text(synthetic.make(600, step=11, words_per=3))

    def test_long_transcript_is_fully_covered_in_order_with_overlap(self):
        chunks = chunking.build_chunks(self.tr.utterances, 1500, 200)
        self.assertGreater(len(chunks), 5)
        seen = []
        for c in chunks:
            self.assertLessEqual(c.tokens(), 1500)
            idx = [u.idx for u in c.utterances]
            self.assertEqual(idx, sorted(idx))
            seen += idx[c.overlap:]
        self.assertEqual(seen, list(range(600)))
        self.assertTrue(all(c.overlap > 0 for c in chunks[1:]))
        self.assertEqual(chunks[0].overlap, 0)
        for prev, cur in zip(chunks, chunks[1:]):
            self.assertEqual([u.idx for u in cur.utterances[:cur.overlap]],
                             [u.idx for u in prev.utterances[-cur.overlap:]])

    def test_timestamps_and_speakers_survive_chunking(self):
        chunks = chunking.build_chunks(self.tr.utterances, 1500, 200)
        original = {(u.ts, u.speaker, u.text) for u in self.tr.utterances}
        chunked = {(u.ts, u.speaker, u.text) for c in chunks for u in c.utterances}
        self.assertEqual(original, chunked)
        self.assertIn("[10:00:00] You: ", chunks[0].text())

    def test_oversized_single_utterance_is_split_keeping_citation(self):
        text = synthetic.HEADER.format(hhmm="09:00", duration="30:00") + \
            "**Speaker 2** (09:00:05)\n" + " ".join("Sentence number %d ends here." % i for i in range(900)) + "\n"
        tr = transcript.parse_text(text)
        chunks = chunking.build_chunks(tr.utterances, 800, 100)
        self.assertGreater(len(chunks), 3)
        for c in chunks:
            self.assertLessEqual(c.tokens(), 800)
            self.assertTrue(all(u.ts == "09:00:05" and u.speaker == "Speaker 2" for u in c.utterances))
        joined = " ".join(u.text for u in chunking.split_long(tr.utterances, 400))
        self.assertEqual(joined, tr.utterances[0].text)

    def test_short_transcript_is_one_chunk(self):
        tr = transcript.parse_file(synthetic.FIXTURE)
        self.assertEqual(len(chunking.build_chunks(tr.utterances, 4500, 350)), 1)
        self.assertEqual(len(chunking.build_chunks(tr.utterances, 2200, 350)), 2)


class MemoryConstraints(unittest.TestCase):
    def test_prompt_always_fits_the_context_window(self):
        from meetingai import prompts
        overhead = util.est_tokens(prompts.EXTRACT_SYSTEM + prompts.EXTRACT_USER)
        for ctx in (4096, 8192, 16384, 32768):
            cfg = config.Config(dict(config.DEFAULTS, context_tokens=ctx, data_dir=tempfile.mkdtemp()), "test")
            total = cfg.effective_chunk_tokens() + cfg.effective_output_tokens() + overhead
            self.assertLessEqual(total, ctx, "context %d overflows" % ctx)

    def test_default_is_16k_and_single_model_single_request(self):
        cfg = config.Config(dict(config.DEFAULTS, data_dir=tempfile.mkdtemp()), "test")
        self.assertEqual(cfg.context_tokens, 16384)
        env = ollama.server_env(cfg)
        self.assertEqual(env["OLLAMA_MAX_LOADED_MODELS"], "1")
        self.assertEqual(env["OLLAMA_NUM_PARALLEL"], "1")
        self.assertEqual(env["OLLAMA_CONTEXT_LENGTH"], "16384")


class Evidence(unittest.TestCase):
    def setUp(self):
        self.tr = transcript.parse_file(synthetic.FIXTURE)

    def test_exact_quote_is_located_even_with_wrong_timestamp(self):
        u, q = evidence.locate_quote("the second definition has a ratchet problem", self.tr.utterances, "14:02:11")
        self.assertEqual((u.ts, u.speaker, q), ("14:05:21", "Speaker 2", "exact"))

    def test_punctuation_and_case_do_not_matter(self):
        self.assertEqual(evidence.match_quality("NO OBJECTION park it please", "No objection. Park it, please."), "exact")

    def test_near_quote_is_approximate_and_fabrication_is_rejected(self):
        u, q = evidence.locate_quote("the second definition has a real ratchet problem each release raises the baseline",
                                     self.tr.utterances, "14:05:21")
        self.assertEqual(q, "approx")
        u, q = evidence.locate_quote("we all agreed to adopt absolute thresholds only and close the matter", self.tr.utterances)
        self.assertIsNone(u)
        self.assertEqual(evidence.locate_quote("yes agreed", self.tr.utterances)[0], None)  # too short

    def test_citation_check_flags_bad_timestamp_and_wrong_speaker(self):
        md = "Fine [14:05:21 Speaker 2]. Wrong time [15:00:00 You]. Wrong person [14:05:21 Speaker 3]."
        out, ok, bad = evidence.check_citations(md, self.tr)
        self.assertEqual((ok, bad), (1, 2))
        self.assertIn("timestamp not in transcript", out)
        self.assertIn("transcript shows Speaker 2", out)

    def test_garbled_passage_is_flagged_without_the_model(self):
        hits = evidence.suspect_passages(self.tr.utterances)
        self.assertEqual([(h["ts"], h["speaker"]) for h in hits], [("14:17:41", "Speaker 3")])
        self.assertIn("the worked", hits[0]["statement"])
        tr = transcript.parse_text(synthetic.make(3) + "**You** (11:00:00)\nThen [inaudible] the budget.\n")
        self.assertEqual(len(evidence.suspect_passages(tr.utterances)), 1)

    def test_prose_that_names_one_speaker_but_cites_another_is_flagged(self):
        md = ("Speaker 2 noted that the definitions differ [14:04:20 You]. "
              "Speaker 3 replied to Speaker 2 about the ratchet [14:05:55 Speaker 3]. "
              "Speaker 2 raised the ratchet problem [14:05:21 Speaker 2].")
        out, ok, bad = evidence.check_citations(md, self.tr)
        self.assertEqual((ok, bad), (2, 1))
        self.assertIn("[14:04:20 You ⚠ sentence names Speaker 2 but cites a line spoken by You]", out)

    def test_grouped_citations_are_split_and_each_one_checked(self):
        md = "Both agreed [14:05:21 Speaker 2; 14:05:55 Speaker 3]. Mixed [14:05:21 Speaker 2, 15:00:00 You]."
        out, ok, bad = evidence.check_citations(md, self.tr)
        self.assertIn("[14:05:21 Speaker 2] [14:05:55 Speaker 3]", out)
        self.assertEqual((ok, bad), (3, 1))
        self.assertIn("[15:00:00 You ⚠ timestamp not in transcript]", out)

    def test_owner_and_deadline_grounding(self):
        near = evidence.window(self.tr.utterances, 34)
        self.assertTrue(evidence.term_in_window("by the twenty seventh", near, self.tr.speakers))
        self.assertTrue(evidence.term_in_window("Speaker 3", near, self.tr.speakers))
        self.assertFalse(evidence.term_in_window("Zebulon Quux", near, self.tr.speakers))
        self.assertFalse(evidence.term_in_window("31 Smarch", near, []))


class LocalOnly(unittest.TestCase):
    def test_non_loopback_host_is_rejected_by_config_and_client(self):
        for host in ("192.168.1.10", "0.0.0.0", "api.example.com", "ollama.com"):
            with self.assertRaises(config.ConfigError):
                config.validate(dict(config.DEFAULTS, ollama_host=host))
            with self.assertRaises(ollama.LocalOnlyViolation):
                ollama.assert_loopback(host)
        for host in ("127.0.0.1", "localhost", "::1"):
            ollama.assert_loopback(host)

    def test_managed_server_environment_is_local_only_and_quiet(self):
        os.environ["OLLAMA_HOST"] = "0.0.0.0:11434"
        os.environ["OLLAMA_DEBUG"] = "1"
        os.environ["HTTPS_PROXY"] = "http://proxy.invalid:3128"
        try:
            cfg = config.Config(dict(config.DEFAULTS, data_dir=tempfile.mkdtemp()), "test")
            env = ollama.server_env(cfg)
        finally:
            for k in ("OLLAMA_HOST", "OLLAMA_DEBUG", "HTTPS_PROXY"):
                del os.environ[k]
        self.assertEqual(env["OLLAMA_HOST"], "127.0.0.1:11434")
        self.assertEqual(env["OLLAMA_NO_CLOUD"], "1")
        self.assertEqual(env["OLLAMA_DEBUG"], "0")
        self.assertNotIn("HTTPS_PROXY", env)
        self.assertIn("(deny network-outbound)", ollama.SANDBOX_PROFILE)

    def test_no_third_party_or_network_modules_in_source(self):
        src = Path(__file__).resolve().parent.parent / "meetingai"
        text = "\n".join(p.read_text() for p in src.glob("*.py"))
        for banned in ("import requests", "import httpx", "openai", "anthropic", "sentry", "analytics", "https://"):
            self.assertNotIn(banned, text, banned)

    def test_detects_stock_versus_no_audio_hushscribe_build(self):
        from meetingai import privacy
        for payload, expected in ((b"xx hushscribe_sys_audio_%@.wav xx", True), (b"patched binary", False)):
            app = Path(tempfile.mkdtemp()) / "HushScribe.app"
            (app / "Contents" / "MacOS").mkdir(parents=True)
            (app / "Contents" / "MacOS" / "HushScribe").write_bytes(payload)
            self.assertIs(privacy.hushscribe_audio_buffering(app), expected)
        self.assertIsNone(privacy.hushscribe_audio_buffering(Path("/nonexistent/HushScribe.app")))

    def test_log_redacts_anything_that_is_not_a_plain_token(self):
        p = Path(tempfile.mkdtemp()) / "l.log"
        util.MetaLog(p).event("job_failed", job="abc123", error="We agreed to adopt the hybrid structure")
        line = p.read_text()
        self.assertIn("job=abc123", line)
        self.assertIn("error=<redacted>", line)
        self.assertNotIn("hybrid", line)
        self.assertEqual(oct(p.stat().st_mode & 0o777), "0o600")


if __name__ == "__main__":
    unittest.main()


class CleanUp(unittest.TestCase):
    """The tidied copy of a transcript that is shown and summarised (synthetic data only)."""

    def setUp(self):
        import synthetic_plenary
        from meetingai import cleanup, transcript
        self.cleanup = cleanup
        self.raw = transcript.parse_text(synthetic_plenary.make()[0])
        self.clean = cleanup.prepare(self.raw)

    def test_fillers_stutters_and_numbers(self):
        c = self.cleanup
        self.assertEqual(c.scrub("Uh so um the the plan is, uh, ready."), "So the plan is, ready.")
        self.assertEqual(c.numbers("a hundred and ninety two countries"), "192 countries")
        self.assertEqual(c.numbers("in twenty twenty four, six hundred thousand offices"), "in 2024, 600,000 offices")
        self.assertEqual(c.numbers("the seventeenth and eighteenth, ten percent, fifteen million"),
                         "the 17th and 18th, 10%, 15 million")
        self.assertEqual(c.numbers("one of the three ways"), "one of the three ways")

    def test_pieces_are_joined_without_the_artificial_breaks(self):
        c = self.cleanup
        self.assertEqual(c.join_pieces("the total number of community members.", "Members reached 53."),
                         "the total number of community members reached 53.")
        self.assertEqual(c.join_pieces("We have about 100 partners in.", "Including developers."),
                         "We have about 100 partners in including developers.")
        self.assertLess(len(self.clean.utterances), len(self.raw.utterances) // 3)
        text = " ".join(u.text for u in self.clean.utterances)
        self.assertIn("240,000 containers", text)
        self.assertNotRegex(text, r"\b(uh|um)\b")

    def test_overlapping_own_speech_is_an_aside_and_left_out_of_the_notes(self):
        c = self.cleanup
        asides = [u for u in self.clean.utterances if u.speaker == c.ASIDE]
        self.assertTrue(asides and "rewrite my remarks" in asides[0].text)
        spoken = [u for u in self.clean.utterances if u.speaker == "You"]
        self.assertTrue(spoken and all("rewrite my remarks" not in u.text for u in spoken))
        self.assertIn("standards researcher", spoken[0].text)        # the real intervention is kept
        notes_input = c.meeting_only(self.clean)
        self.assertNotIn(c.ASIDE, notes_input.speakers)
        self.assertTrue(any("asides" in w for w in notes_input.warnings))

    def test_glossary_replaces_whole_phrases_only(self):
        import tempfile
        c = self.cleanup
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
            fh.write("# heard = meant\npulse training = post-training\ntide water = Tidewater\n")
        rules = c.load_glossary(fh.name)
        self.assertEqual(c.apply_glossary("In pulse training the hype reports help, not the hype.", rules),
                         "In post-training the hype reports help, not the hype.")
        self.assertEqual(c.glossary_terms(fh.name), ["post-training", "Tidewater"])
        os.unlink(fh.name)


class LoudspeakerEcho(unittest.TestCase):
    """A video or a call played through the speakers reaches the microphone too. Those
    repeats must not be shown as the recording person's own words (synthetic data only)."""

    def _transcript(self, with_own_speech):
        import synthetic_plenary
        from synthetic import HEADER, fmt
        raw = transcript.parse_text(synthetic_plenary.make()[0])
        remote = [u for u in raw.utterances if u.speaker != "You"]
        body = HEADER.format(hhmm="14:00", duration="04:00")
        rows = []
        for u in remote:
            rows.append((u.seconds, "Speaker 2", u.text))
            heard = u.text.replace("Lindholm", "Lyndon").replace("Tidewater", "tide water")   # room acoustics
            rows.append((u.seconds + 1, "You", heard))
        if with_own_speech:
            rows.append((remote[-1].seconds + 40, "You", "Right, that video was useful, let me write down the template idea."))
        for sec, who, text in sorted(rows):
            body += "**%s** (%s)\n%s\n\n" % (who, fmt(sec), text)
        return transcript.parse_text(body)

    def test_echo_is_removed_and_reported(self):
        from meetingai import cleanup
        clean = cleanup.prepare(self._transcript(False))
        self.assertEqual(clean.speakers, ["Speaker 2"])
        self.assertTrue(any("picked up what was playing" in w and "Nothing else was said" in w for w in clean.warnings))

    def test_own_words_after_the_video_are_kept(self):
        from meetingai import cleanup
        clean = cleanup.prepare(self._transcript(True))
        mine = [u for u in clean.utterances if u.speaker == "You"]
        self.assertEqual(len(mine), 1)
        self.assertIn("write down the template idea", mine[0].text)
        self.assertFalse(any(u.speaker == cleanup.ASIDE for u in clean.utterances))


class NameSuggestions(unittest.TestCase):
    """Introduced names are offered for numbered voices, never applied, and only when unambiguous."""

    class U:
        def __init__(self, ts, speaker):
            self.ts, self.speaker = ts, speaker

    def test_offered_only_when_clear(self):
        from meetingai import library
        U = self.U
        utts = [U("10:00:05", "You"), U("10:00:20", "Speaker 2"), U("10:01:00", "Speaker 3"),
                U("10:02:00", "Speaker 2"), U("10:03:00", "Them"), U("10:04:00", "Speaker 4"),
                U("10:05:00", "Speaker 4"), U("10:06:00", "Speaker 5")]
        people = [{"name": "Mara Quill, Harbour Trust", "ts": "10:00:20"},
                  {"name": "Mara Quill, Harbour Trust", "ts": "10:02:00"},      # same name twice: fine
                  {"name": "Ines Dorr", "ts": "10:01:00"},
                  {"name": "Tomas Reel", "ts": "10:03:00"},                     # "Them": never offered
                  {"name": "Avo Lind", "ts": "10:04:00"}, {"name": "Bea Storm", "ts": "10:05:00"},  # two names, one voice
                  {"name": "Nobody", "ts": "11:00:00"}]                         # no such line
        got = library.suggest_names(utts, people, {})
        self.assertEqual(got, {"Speaker 2": "Mara Quill, Harbour Trust", "Speaker 3": "Ines Dorr"})
        # A label the user already named gets no offer, and a name already in use is not offered again.
        self.assertEqual(library.suggest_names(utts, people, {"Speaker 2": "Mara"}), {"Speaker 3": "Ines Dorr"})
        self.assertEqual(library.suggest_names(utts, people, {"Speaker 5": "ines dorr"}),
                         {"Speaker 2": "Mara Quill, Harbour Trust"})
        # The same name on two voices: the grouping or the introduction is wrong, so neither is offered.
        twice = people + [{"name": "Ines Dorr", "ts": "10:06:00"}]
        self.assertEqual(library.suggest_names(utts, twice, {}), {"Speaker 2": "Mara Quill, Harbour Trust"})
        self.assertEqual(library.suggest_names(utts, None, {}), {})


class Timing(unittest.TestCase):
    """Speaking time and pace are worked out from the clock times of a synthetic transcript."""

    def rehearsal(self):
        # A talk in three parts at 150 words a minute (30 words every 12 s), with silences of
        # 20 s and 9 s between the parts. Part lengths: 60 s, 48 s, 36 s.
        body = synthetic.HEADER.format(hhmm="10:00", duration="03:00")
        t = 10 * 3600
        for n, wait in ((5, 20), (4, 9), (3, 0)):
            for _ in range(n):
                t += 12
                body += "**You** (%s)\n%s\n\n" % (synthetic.fmt(t), " ".join(["harbour"] * 30))
            t += wait
        return transcript.parse_text(body)

    def test_rehearsal_parts_pace_and_pauses(self):
        from meetingai import timing
        r = timing.measure(self.rehearsal())
        self.assertTrue(r["solo"])
        self.assertEqual(len(r["parts"]), 3)
        for part, want in zip(r["parts"], (60, 48, 36)):
            self.assertAlmostEqual(part["seconds"], want, delta=4)
            self.assertAlmostEqual(part["wpm"], 150, delta=15)
        self.assertAlmostEqual(r["length"], 60 + 20 + 48 + 9 + 36, delta=4)
        self.assertAlmostEqual(r["wpm"], 150, delta=10)
        self.assertEqual([p["seconds"] for p in r["pauses"]][0], max(p["seconds"] for p in r["pauses"]))
        self.assertAlmostEqual(r["pauses"][0]["seconds"], 20, delta=4)
        self.assertEqual(r["words"], 12 * 30)

    def test_exact_times_from_the_recorder_are_used_as_they_are(self):
        from meetingai import timing
        # Three parts of 41.5 s, 30.25 s and 20 s of speech with silences of 12.5 s and 6 s. The
        # clock times in brackets are deliberately useless (all the same second).
        body = synthetic.HEADER.format(hhmm="10:00", duration="03:00")
        t, spans = 2.0, []
        for pieces, wait in (((10.0, 11.5, 20.0), 12.5), ((15.25, 15.0), 6.0), ((20.0,), 0)):
            first = t
            for d in pieces:
                body += "**You** (10:00:00) <!--t %.2f %.2f-->\n%s\n\n" % (t, d, " ".join(["harbour"] * int(d * 2.5)))
                t += d + 0.4            # a breath between pieces
            spans.append(t - 0.4 - first)
            t += wait - 0.4
        tr = transcript.parse_text(body)
        self.assertEqual((tr.utterances[0].start, tr.utterances[0].dur), (2.0, 10.0))
        r = timing.measure(tr)
        self.assertTrue(r["exact"])
        self.assertTrue(r["solo"])
        self.assertEqual([p["seconds"] for p in r["parts"]], [int(round(x)) for x in spans])
        self.assertEqual([p["seconds"] for p in r["pauses"]], [12, 6])     # 12.5 rounds to even
        self.assertEqual(r["speaking"], int(round(10 + 11.5 + 20 + 15.25 + 15 + 20)))
        self.assertAlmostEqual(r["parts"][0]["wpm"], 150, delta=2)      # word counts are whole numbers

    def test_a_transcript_with_some_times_missing_is_estimated(self):
        from meetingai import timing
        body = synthetic.HEADER.format(hhmm="10:00", duration="01:00")
        body += "**You** (10:00:12) <!--t 2.00 10.00-->\n%s\n\n" % " ".join(["harbour"] * 30)
        body += "**You** (10:00:24)\n%s\n\n" % " ".join(["harbour"] * 30)
        self.assertFalse(timing.measure(transcript.parse_text(body))["exact"])

    def test_meeting_gives_shares_not_parts(self):
        from meetingai import timing
        # Each speaker has words of their own, so nothing is taken for loudspeaker echo.
        body = synthetic.HEADER.format(hhmm="10:00", duration="05:00")
        for i in range(30):
            who = ("You", "Speaker 2", "Speaker 3")[i % 3]
            body += "**%s** (%s)\n%s\n\n" % (who, synthetic.fmt(36000 + i * 10), " ".join([who.split()[-1].lower() + "word"] * 20))
        tr = transcript.parse_text(body)
        r = timing.measure(tr, {"Speaker 2": "Ana"})
        self.assertFalse(r["solo"])
        self.assertEqual(r["parts"], [])
        self.assertEqual([s["label"] for s in r["speakers"]], ["You", "Ana", "Speaker 3"])
        self.assertAlmostEqual(sum(s["share"] for s in r["speakers"]), 100, delta=2)

    def test_empty_transcript(self):
        from meetingai import timing
        tr = transcript.parse_text(synthetic.make(1))
        tr.utterances.clear()
        self.assertEqual(timing.measure(tr)["length"], 0)
