"""Pipeline and CLI tests against an in-process fake Ollama on 127.0.0.1.

Covers: end-to-end output format, timestamp and speaker fidelity, rejection of
fabricated claims, duplicate prevention, retry after failure, model/server
unavailability, permissions, log hygiene and offline (loopback-only) operation.
"""
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import synthetic  # noqa: E402
from fake_ollama import FAKE_DECISION, FakeOllama  # noqa: E402
from meetingai import cli, config, ollama, privacy, transcript  # noqa: E402
from meetingai.pipeline import Pipeline  # noqa: E402
from meetingai.state import DONE, FAILED, JobStore  # noqa: E402
from meetingai.util import MetaLog, sha256_file  # noqa: E402

HEADINGS = [
    "## Transcript integrity", "## 1. Executive summary", "## 2. Detailed substantive discussion",
    "## 3. Main arguments and supporting reasoning", "## 4. Objections and counterarguments",
    "## 5. Important qualifications and minority positions", "## 6. Explicit decisions and agreements",
    "## 7. Proposed decisions that were not adopted", "## 8. Action items and responsible parties",
    "## 9. Deadlines", "## 10. Unresolved questions",
    "## 11. Technical terminology and formulations worth retaining",
    "## 12. Uncertain or potentially mistranscribed passages", "## Verification report",
]


class Base(unittest.TestCase):
    models = ("qwen3.5:9b", "ministral-3:8b")

    def setUp(self):
        self.fake = FakeOllama(self.models)
        self.addCleanup(self.fake.stop)
        self.data = Path(tempfile.mkdtemp(prefix="lma-test-"))
        self.addCleanup(shutil.rmtree, str(self.data), True)
        self.cfg = self.make_cfg()
        self.cfg.ensure_dirs()
        self.src = synthetic.write(self.cfg.transcripts / synthetic.FIXTURE.name, synthetic.FIXTURE.read_text())
        patches = [mock.patch.object(privacy, "memory_free_percent", return_value=60),
                   mock.patch.object(privacy, "capture_in_progress", return_value=None),
                   mock.patch.dict(os.environ, {"LMA_DATA_DIR": str(self.data)})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def make_cfg(self, **over):
        vals = dict(config.DEFAULTS, data_dir=str(self.data), ollama_port=self.fake.port,
                    settle_seconds=1, manage_server=False, llm_retries=1, rename_transcripts=False)
        vals.update(over)
        cfg_dir = self.data / "config"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        import json
        (cfg_dir / "config.json").write_text(json.dumps(
            {k: v for k, v in vals.items() if k != "data_dir"}))
        return config.Config(vals, "test")

    def pipe(self, cfg=None):
        cfg = cfg or self.cfg
        return Pipeline(cfg, ollama.OllamaClient(cfg), JobStore(cfg.state), MetaLog(cfg.logs / "lma.log"),
                        progress=lambda s: None)

    def run_cli(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(list(argv))
        return code, buf.getvalue()


class SubjectIndex(Base):
    """The index of subjects across meetings is built from verified notes; the model only names headings."""

    def two_meetings(self):
        from meetingai import syntopicon
        other = synthetic.write(self.cfg.transcripts / "2026-11-19 09-00-00 Call Recording.md",
                                synthetic.make(n_utterances=30, start=9 * 3600))
        for src in (self.src, other):
            self.pipe().process(src)
        return syntopicon, other

    def test_index_lists_verified_points_under_shared_headings(self):
        syntopicon, _ = self.two_meetings()
        client = ollama.OllamaClient(self.cfg)
        done, total = syntopicon.update(self.cfg, client)
        self.assertEqual((done, total), (2, 2))
        doc = json.loads((self.data / "index" / "syntopicon.json").read_text())
        names = [s["name"] for s in doc["subjects"]]
        # The fake model also offers a speaker label and an over-long phrase: both are refused.
        # "Shared matters" and "Shared matter" are one heading, and a topic gets two at most:
        # the shared one, listed first, and one that only this meeting has.
        self.assertEqual(names[0], "Shared matters")
        self.assertEqual(len(names), 3)
        self.assertTrue(all(n.startswith("Lone ") for n in names[1:]))
        self.assertEqual([s["meetings"] for s in doc["subjects"]], [2, 1, 1])
        subject = doc["subjects"][0]
        self.assertEqual(subject["meetings"], 2)
        notes = {n["source_sha256"]: n for n in syntopicon.meetings(self.cfg)}
        for entry in subject["entries"]:
            n = notes[entry["sha"]]
            self.assertEqual([t["title"] for t in entry["topics"]], [t["title"] for t in n["topics"]])
            said = {i["statement"] for i in n["items"]}
            points = [p for t in entry["topics"] for p in t["points"]]
            self.assertTrue(points)
            for p in points:                      # nothing in the index that is not a verified point
                self.assertIn(p["text"], said)
                self.assertRegex(p["ts"], r"^\d{2}:\d{2}:\d{2}$")
        self.assertFalse(any(FAKE_DECISION in json.dumps(doc) for _ in [0]))
        md = self.data / "index" / "syntopicon.md"
        self.assertIn("## Shared matters", md.read_text())
        self.assertIn("## Subjects in more than one meeting", md.read_text())
        self.assertIn("# In one meeting only", md.read_text())
        for f in (md, self.data / "index" / "syntopicon.json", self.data / "state" / "syntopicon.json"):
            self.assertEqual(f.stat().st_mode & 0o777, 0o600)
        # A second run has nothing to file and does not call the model.
        before = self.fake.index_calls
        self.assertEqual(syntopicon.update(self.cfg, client), (0, 2))
        self.assertEqual(self.fake.index_calls, before)

    def test_rebuild_files_twice_and_offers_only_shared_headings_the_second_time(self):
        syntopicon, _ = self.two_meetings()
        client = ollama.OllamaClient(self.cfg)
        self.assertEqual(syntopicon.update(self.cfg, client, rebuild=True), (2, 2))
        self.assertEqual(self.fake.index_calls, 4)
        # The first filing of the second round is offered the shared heading and no one-off heading.
        offered = self.fake.chat_calls()[-2]["messages"][1]["content"].split("TOPICS OF THIS MEETING:")[0]
        self.assertIn("- Shared matters", offered)
        self.assertNotIn("Lone ", offered)

    def test_deleted_notes_leave_the_index(self):
        syntopicon, other = self.two_meetings()
        syntopicon.update(self.cfg, ollama.OllamaClient(self.cfg))
        sha = sha256_file(other)
        for f in list(self.cfg.notes.glob("2026-11-19*")):
            f.unlink()
        code, _ = self.run_cli("forget-json", sha)
        self.assertEqual(code, 0)
        doc = json.loads((self.data / "index" / "syntopicon.json").read_text())
        self.assertEqual(doc["indexed"], 1)
        self.assertEqual({e["sha"] for s in doc["subjects"] for e in s["entries"]}, {sha256_file(self.src)})
        self.assertNotIn(sha, (self.data / "state" / "syntopicon.json").read_text())

    def test_notes_made_from_the_command_line_are_filed_automatically(self):
        code, out = self.run_cli("process", str(self.src))
        self.assertEqual(code, 0)
        self.assertIn("filed in the subject index", out)
        code, out = self.run_cli("index")
        self.assertIn("up to date: 1 meeting", out)
        code, out = self.run_cli("index-json")
        self.assertEqual(json.loads(out)["pending"], 0)


class EndToEnd(Base):
    def test_notes_have_all_required_sections_in_order(self):
        res = self.pipe().process(self.src)
        md = res.notes_path.read_text()
        pos = [md.index(h) for h in HEADINGS]
        self.assertEqual(pos, sorted(pos))
        self.assertTrue(md.startswith("---\ntype: meeting-notes\n"))
        self.assertIn('model: "qwen3.5:9b"', md)
        self.assertIn('source_sha256: "%s"' % sha256_file(self.src), md)
        self.assertEqual(res.notes_path.name, "2026-11-18 14-02-11 Call Recording.notes.qwen3.5-9b.md")

    def test_every_citation_in_item_sections_exists_with_the_right_speaker(self):
        res = self.pipe().process(self.src)
        md = res.notes_path.read_text()
        body = md[md.index("## 3."):md.index("## Verification report")]
        tr = transcript.parse_file(self.src)
        truth = {(u.ts, u.speaker) for u in tr.utterances}
        cites = re.findall(r"\[(\d\d:\d\d:\d\d) ([^\]]+)\]", body)
        self.assertGreater(len(cites), 10)
        for c in cites:
            self.assertIn(c, truth)

    def test_fabricated_decision_owner_and_deadline_never_reach_the_notes(self):
        res = self.pipe().process(self.src)
        md = res.notes_path.read_text()
        main, report = md.split("## Verification report")
        self.assertNotIn("Mars", main)
        self.assertIn("_No explicit decisions or agreements were found", main)
        self.assertIn("Mars", report)                    # disclosed as excluded
        self.assertIn("quoted words not found in the transcript", report)
        self.assertNotIn(FAKE_DECISION, md)
        self.assertNotIn("Zebulon", main.split("## 8.")[1].split("## 9.")[0].split("\n- [")[0])
        self.assertIn("| not stated | not stated |", main)
        self.assertIn("_No deadlines were actually specified", main)
        self.assertNotIn("Wrong Label]", md)             # speaker corrected from transcript
        self.assertIn("speaker corrected", main)
        self.assertGreaterEqual(res.stats["items_rejected"], 1)

    def test_garbled_passage_reaches_section_12(self):
        md = self.pipe().process(self.src).notes_path.read_text()
        sec = md[md.index("## 12."):md.index("## Verification report")]
        self.assertIn("[14:17:41 Speaker 3]", sec)
        self.assertIn("detected automatically", sec)

    def test_invalid_citations_in_model_prose_are_flagged_not_hidden(self):
        res = self.pipe().process(self.src)
        md = res.notes_path.read_text()
        self.assertIn("[23:59:59 Speaker 9 ⚠ timestamp not in transcript]", md)
        self.assertGreaterEqual(res.stats["citations_invalid"], 1)

    def test_original_is_preserved_untouched_and_outputs_are_private(self):
        before = self.src.read_bytes()
        res = self.pipe().process(self.src)
        self.assertEqual(self.src.read_bytes(), before)
        copies = list(self.cfg.originals.iterdir())
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_bytes(), before)
        self.assertEqual(copies[0].stat().st_mode & 0o777, 0o400)
        self.assertEqual(res.notes_path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(privacy.bad_permissions(self.cfg), [])

    def test_incomplete_transcript_is_flagged_in_notes(self):
        p = synthetic.write(self.cfg.transcripts / "cut.md", synthetic.make(9, duration="00:00") +
                            "**Speaker 2** (10:30:00)\nand the reason for that is\n", age=7200)
        md = self.pipe().process(p).notes_path.read_text()
        self.assertIn("This transcript may be incomplete or degraded", md)
        self.assertIn("never finalised", md)

    def test_long_transcript_uses_several_sections_and_requested_context(self):
        p = synthetic.write(self.cfg.transcripts / "long.md", synthetic.make(900, step=7, words_per=3))
        res = self.pipe().process(p)
        self.assertGreater(res.stats["chunks"], 8)
        calls = self.fake.chat_calls()
        self.assertTrue(all(c["options"]["num_ctx"] == 16384 for c in calls))
        self.assertTrue(all(c["stream"] is False for c in calls))
        from meetingai.util import est_tokens
        for c in calls:
            size = sum(est_tokens(m["content"]) for m in c["messages"]) + c["options"]["num_predict"]
            self.assertLessEqual(size, 16384)


    def test_dense_section_that_overflows_output_is_split_and_completed(self):
        self.fake.truncate_over_lines = 12          # the 42-utterance fixture cannot fit in one answer
        res = self.pipe().process(self.src)
        self.assertEqual(res.status, "done")
        md = res.notes_path.read_text()
        tr = transcript.parse_file(self.src)
        cited = set(re.findall(r"\*\*\[(\d\d:\d\d:\d\d) ", md))
        self.assertIn(tr.utterances[0].ts, cited)      # first and last parts both analysed
        self.assertTrue(any(ts >= "14:15:00" for ts in cited))

    def test_output_limit_that_cannot_be_resolved_fails_cleanly(self):
        self.fake.truncate_over_lines = 0
        with self.assertRaises(ollama.LLMError):
            self.pipe().process(self.src)


class TitlesAndStructuredOutput(Base):
    def setUp(self):
        super().setUp()
        self.cfg = self.make_cfg(rename_transcripts=True)

    def test_meeting_gets_a_title_and_generic_file_is_renamed(self):
        before = self.src.read_bytes()
        res = self.pipe().process(self.src)
        title = "Risk Thresholds - Absolute vs - or Relative"
        new = self.cfg.transcripts / ("2026-11-18 14-02-11 %s.md" % title)
        self.assertFalse(self.src.exists())
        self.assertEqual(new.read_bytes(), before)                 # renamed, content untouched
        self.assertEqual(res.notes_path.name, "2026-11-18 14-02-11 %s.notes.qwen3.5-9b.md" % title)
        md = res.notes_path.read_text()
        self.assertIn("# Meeting notes — %s" % title, md)
        self.assertIn('title: "%s"' % title, md)
        job = JobStore(self.cfg.state).get(res.sha256, "qwen3.5:9b")
        self.assertEqual((job["title"], job["source_path"]), (title, str(new)))
        self.assertEqual(self.pipe().process(new).status, "skipped")

    def test_structured_sidecar_matches_the_notes(self):
        import json
        res = self.pipe().process(self.src)
        side = res.notes_path.with_suffix(".json")
        data = json.loads(side.read_text())
        self.assertEqual(side.stat().st_mode & 0o777, 0o600)
        self.assertEqual(data["schema"], 1)
        self.assertEqual(data["model"], "qwen3.5:9b")
        self.assertEqual(data["speakers"], ["You", "Speaker 2", "Speaker 3"])
        self.assertTrue(data["title"].startswith("Risk Thresholds"))
        self.assertGreater(len(data["items"]), 10)
        self.assertTrue(all(set(i) <= set(("type", "statement", "reasoning", "basis", "speaker", "ts",
                                           "quote", "owner", "due", "flags", "reason")) for i in data["items"]))
        self.assertTrue(any("Mars" in r["statement"] for r in data["rejected"]))
        self.assertFalse(any("Mars" in i["statement"] for i in data["items"]))
        self.assertEqual(data["stats"]["items_rejected"], len(data["rejected"]))

    def test_second_model_reuses_title_and_reprocess_replaces_old_named_notes(self):
        old = self.make_cfg(rename_transcripts=False)
        first = self.pipe(old).process(self.src)                   # notes under the generic name
        self.assertTrue(first.notes_path.exists())
        res = self.pipe().process(self.src, force=True)            # now titled and renamed
        self.assertFalse(first.notes_path.exists())                # superseded file removed
        self.assertFalse(first.notes_path.with_suffix(".json").exists())
        new = Path(JobStore(self.cfg.state).get(res.sha256, "qwen3.5:9b")["source_path"])
        calls = self.fake.title_calls
        other = self.pipe().process(new, model="ministral-3:8b")
        self.assertEqual(self.fake.title_calls, calls)             # title reused, not regenerated
        self.assertIn("Risk Thresholds", other.notes_path.name)
        self.assertEqual(len(list(self.cfg.notes.glob("*.md"))), 2)

    def test_descriptive_names_are_kept(self):
        named = self.src.with_name("2026-11-18 14-02-11 Budget review with Dana.md")
        self.src.rename(named)
        res = self.pipe().process(named)
        self.assertTrue(named.exists())
        self.assertIn("# Meeting notes — Budget review with Dana", res.notes_path.read_text())
        self.assertEqual(getattr(self.fake, "title_calls", 0), 0)

    def test_json_commands_for_the_app(self):
        import json
        code, out = self.run_cli("list-json")
        lib = json.loads(out)
        self.assertEqual([(m["kind"], m["state"], m["titled"], m["jobs"]) for m in lib["meetings"]],
                         [("meeting", "complete", False, [])])
        self.assertEqual(lib["meetings"][0]["when"], "2026-11-18 14:02")
        self.run_cli("latest")
        lib = json.loads(self.run_cli("list-json")[1])["meetings"][0]
        self.assertTrue(lib["title"].startswith("Risk Thresholds"))
        self.assertEqual((lib["jobs"][0]["status"], lib["jobs"][0]["structured"]), ("done", True))
        code, out = self.run_cli("show-json", lib["path"])
        doc = json.loads(out)
        self.assertEqual(len(doc["utterances"]), 42)
        self.assertEqual(doc["utterances"][1], {"ts": "14:02:39", "speaker": "Speaker 2",
                                                "text": doc["utterances"][1]["text"]})
        self.assertEqual(doc["notes"]["title"], lib["title"])
        self.assertEqual(doc["models_done"], ["qwen3.5:9b"])
        info = json.loads(self.run_cli("info-json")[1])
        self.assertEqual(info["notes_model"], "qwen3.5:9b")
        self.assertIn("speech_model", info)
        code, out = self.run_cli("show-json", "does-not-exist.md")
        self.assertEqual(code, 2)
        self.assertIn("error", json.loads(out))

    def test_killed_run_is_not_shown_as_running_and_old_notes_stay_visible(self):
        import json
        res = self.pipe().process(self.src)
        store = JobStore(self.cfg.state)
        store.update(res.sha256, "qwen3.5:9b", status="running")      # as left behind by a killed redo
        m = json.loads(self.run_cli("list-json")[1])["meetings"][0]
        self.assertEqual((m["jobs"][0]["status"], m["jobs"][0]["error"]), ("done", "interrupted before it finished"))
        self.assertIsNotNone(json.loads(self.run_cli("show-json", m["path"])[1])["notes"])
        res.notes_path.unlink()
        m = json.loads(self.run_cli("list-json")[1])["meetings"][0]
        self.assertEqual(m["jobs"][0]["status"], "failed")

    def test_rename_moves_transcript_and_notes_and_keeps_them_linked(self):
        import json
        res = self.pipe().process(self.src)
        old = Path(JobStore(self.cfg.state).get(res.sha256, "qwen3.5:9b")["source_path"])
        before = old.read_bytes()
        code, out = self.run_cli("rename-json", str(old), 'Board prep: "Q4" budget/plan')
        new = Path(json.loads(out)["path"])
        self.assertEqual(new.name, "2026-11-18 14-02-11 Board prep - Q4 budget - plan.md")
        self.assertEqual(new.read_bytes(), before)
        self.assertFalse(old.exists())
        m = json.loads(self.run_cli("list-json")[1])["meetings"][0]
        self.assertEqual((m["title"], m["jobs"][0]["status"], m["jobs"][0]["structured"]),
                         ("Board prep - Q4 budget - plan", "done", True))
        notes = Path(m["jobs"][0]["notes_path"])
        self.assertTrue(notes.name.startswith("2026-11-18 14-02-11 Board prep - Q4 budget - plan.notes."))
        self.assertIn("# Meeting notes — Board prep - Q4 budget - plan", notes.read_text())
        self.assertEqual(json.loads(self.run_cli("show-json", str(new))[1])["notes"]["title"], "Board prep - Q4 budget - plan")
        self.assertEqual(self.pipe().process(new).status, "skipped")
        self.assertEqual(self.run_cli("rename-json", str(new), "  ")[0], 2)

    def test_files_listed_for_deletion_and_forget_clears_records(self):
        import json
        res = self.pipe().process(self.src)
        m = json.loads(self.run_cli("list-json")[1])["meetings"][0]
        names = sorted(Path(f).parent.name for f in m["files"])
        self.assertEqual(names, ["notes", "notes", "originals", "transcripts"])
        for f in m["files"]:
            os.chmod(f, 0o600)
            os.unlink(f)
        self.assertEqual(json.loads(self.run_cli("forget-json", res.sha256)[1])["removed"], 1)
        self.assertEqual(json.loads(self.run_cli("list-json")[1])["meetings"], [])
        self.assertEqual(list(self.cfg.work.iterdir()), [])
        self.assertIsNone(JobStore(self.cfg.state).get(res.sha256, "qwen3.5:9b"))

    def test_speaker_names_are_applied_on_display_only(self):
        import json
        res = self.pipe().process(self.src)
        path = JobStore(self.cfg.state).get(res.sha256, "qwen3.5:9b")["source_path"]
        raw = Path(path).read_bytes()
        self.run_cli("speaker-json", path, "Speaker 2", "Dana [Ops]")
        doc = json.loads(self.run_cli("show-json", path)[1])
        self.assertEqual(doc["speakers"], ["You", "Dana Ops", "Speaker 3"])
        self.assertEqual(doc["utterances"][1]["speaker"], "Dana Ops")
        self.assertEqual(doc["speaker_labels"][1], {"label": "Speaker 2", "name": "Dana Ops", "suggested": ""})
        self.assertFalse(any(i.get("speaker") == "Speaker 2" for i in doc["notes"]["items"]))
        self.assertNotIn("Speaker 2", doc["notes"]["discussion_md"] + doc["notes"]["summary_md"])
        self.assertEqual(Path(path).read_bytes(), raw)                       # transcript untouched
        self.assertIn("Speaker 2", res.notes_path.parent.joinpath(Path(path).stem + ".notes.qwen3.5-9b.md").read_text())
        self.run_cli("speaker-json", path, "Speaker 2", "")
        self.assertEqual(json.loads(self.run_cli("show-json", path)[1])["speakers"], ["You", "Speaker 2", "Speaker 3"])

    def test_title_cleaning(self):
        from meetingai.pipeline import clean_title, title_from_name
        self.assertEqual(clean_title('  "Hybrid Risk Ceiling."  '), "Hybrid Risk Ceiling")
        self.assertEqual(clean_title("a/b:c"), "a - b - c")
        self.assertLessEqual(len(clean_title("word " * 40)), 64)
        self.assertEqual(clean_title(""), "")
        self.assertEqual(title_from_name("2026-11-20 10-14-28 Call Recording"), "")
        self.assertEqual(title_from_name("2026-11-20 10-14-28 Weekly sync"), "Weekly sync")
        self.assertEqual(title_from_name("My notes"), "My notes")


class DuplicatesAndRetries(Base):
    def test_second_run_is_skipped_without_calling_the_model(self):
        self.assertEqual(self.pipe().process(self.src).status, "done")
        n = len(self.fake.chat_calls())
        self.assertEqual(self.pipe().process(self.src).status, "skipped")
        self.assertEqual(len(self.fake.chat_calls()), n)
        self.assertEqual(len(list(self.cfg.notes.glob("*.md"))), 1)

    def test_renamed_transcript_is_recognised_as_already_processed(self):
        self.pipe().process(self.src)
        renamed = self.src.with_name("2026-11-18 14-02-11 Thresholds discussion.md")
        self.src.rename(renamed)
        self.assertEqual(self.pipe().process(renamed).status, "skipped")

    def test_force_and_other_model_produce_separate_outputs(self):
        self.pipe().process(self.src)
        self.assertEqual(self.pipe().process(self.src, force=True).status, "done")
        res = self.pipe().process(self.src, model="ministral-3:8b")
        self.assertEqual(res.status, "done")
        self.assertEqual(sorted(p.name.split(".notes.")[1] for p in self.cfg.notes.glob("*.md")),
                         ["ministral-3-8b.md", "qwen3.5-9b.md"])
        self.assertEqual(len(list(self.cfg.originals.iterdir())), 1)

    def test_failed_job_is_recorded_and_retry_resumes_from_saved_sections(self):
        p = synthetic.write(self.cfg.transcripts / "long.md", synthetic.make(900, step=7, words_per=3))
        self.fake.fail_after_chunks = 2
        with self.assertRaises(ollama.LLMError):
            self.pipe().process(p)
        job = JobStore(self.cfg.state).get(sha256_file(p), "qwen3.5:9b")
        self.assertEqual(job["status"], FAILED)
        self.assertIn("LLMError", job["error"])
        self.assertEqual(list(self.cfg.notes.glob("*.md")), [])
        self.fake.fail_after_chunks = None
        before = len(self.fake.chat_calls())
        res = self.pipe().process(p)
        self.assertEqual(res.status, "done")
        extractions = [c for c in self.fake.chat_calls()[before:] if "items" in (c.get("format") or {}).get("properties", {})]
        self.assertEqual(len(extractions), res.stats["chunks"] - 2)
        job = JobStore(self.cfg.state).get(sha256_file(p), "qwen3.5:9b")
        self.assertEqual((job["status"], job["attempts"]), (DONE, 2))

    def test_malformed_model_output_is_retried(self):
        self.fake.bad_json_remaining = 1
        self.assertEqual(self.pipe().process(self.src).status, "done")

    def test_persistently_malformed_output_fails_cleanly(self):
        self.fake.bad_json_remaining = 99
        with self.assertRaises(ollama.LLMError):
            self.pipe().process(self.src)
        self.assertEqual(list(self.cfg.notes.glob("*.md")), [])


class ErrorsAndCli(Base):
    def test_model_unavailable(self):
        with self.assertRaises(ollama.ModelUnavailable) as cm:
            self.pipe().process(self.src, model="not-installed:1b")
        self.assertIn("ollama pull not-installed:1b", str(cm.exception))
        code, out = self.run_cli("process", str(self.src), "--model", "not-installed:1b")
        self.assertEqual(code, 5)
        self.assertIn("Model unavailable", out)

    def test_server_unavailable(self):
        self.fake.stop()
        self.fake = FakeOllama(self.models)  # keeps cleanup valid; cfg still points at the dead port
        code, out = self.run_cli("process", str(self.src))
        self.assertEqual(code, 6)
        self.assertIn("Ollama is not running", out)

    def test_unfinished_transcript_is_refused(self):
        live = synthetic.write(self.cfg.transcripts / "live.md", synthetic.make(5, duration="00:00"), age=30)
        code, out = self.run_cli("process", str(live))
        self.assertEqual(code, 1)
        self.assertIn("not finished yet", out)
        self.assertEqual(self.fake.chat_calls(), [])

    def test_invalid_file_fails_without_stopping_the_batch(self):
        synthetic.write(self.cfg.transcripts / "junk.md", "# Shopping\n- eggs\n")
        code, out = self.run_cli("all")
        self.assertEqual(code, 1)
        self.assertIn("✗", out)
        self.assertIn("✓ notes written", out)

    def test_capture_in_progress_blocks_summarization(self):
        with mock.patch.object(privacy, "capture_in_progress", return_value="HushScribe is currently capturing audio"):
            code, out = self.run_cli("latest")
        self.assertEqual(code, 4)
        self.assertEqual(self.fake.chat_calls(), [])

    def test_low_memory_blocks_summarization(self):
        with mock.patch.object(privacy, "memory_free_percent", return_value=5):
            code, out = self.run_cli("latest")
        self.assertEqual(code, 4)
        self.assertIn("memory", out)

    def test_cli_latest_all_status_notes(self):
        older = synthetic.write(self.cfg.transcripts / "older.md", synthetic.make(12), age=9000)
        code, out = self.run_cli("latest")
        self.assertEqual(code, 0)
        self.assertIn(self.src.name, out)
        code, out = self.run_cli("all")
        self.assertIn("1 transcript(s) to process", out)
        self.assertIn(older.name, out)
        code, out = self.run_cli("all")
        self.assertIn("0 transcript(s) to process", out)
        code, out = self.run_cli("status")
        self.assertEqual(out.count("qwen3.5:9b: done"), 2)
        code, out = self.run_cli("notes")
        self.assertEqual(len(re.findall(r"\.notes\.qwen3\.5-9b\.md", out)), 2)
        code, out = self.run_cli("notes", "1")
        self.assertIn("## 1. Executive summary", out)
        code, out = self.run_cli("reprocess", "latest", "--model", "ministral-3:8b")
        self.assertEqual(code, 0)
        code, out = self.run_cli("models")
        self.assertEqual(code, 0)
        self.assertIn("available", out)

    def test_model_is_unloaded_after_a_run(self):
        self.run_cli("latest")
        gen = [p for path, p in self.fake.requests if path == "/api/generate"]
        self.assertEqual(gen[-1]["keep_alive"], 0)


class OfflineAndHygiene(Base):
    def test_all_traffic_goes_to_loopback_even_with_a_proxy_configured(self):
        seen = []
        real = ollama.urllib.request.Request

        def spy(url, *a, **k):
            seen.append(url)
            return real(url, *a, **k)
        with mock.patch.dict(os.environ, {"HTTP_PROXY": "http://proxy.invalid:9", "http_proxy": "http://proxy.invalid:9",
                                          "ALL_PROXY": "http://proxy.invalid:9"}), \
                mock.patch.object(ollama.urllib.request, "Request", side_effect=spy):
            self.assertEqual(self.pipe().process(self.src).status, "done")
        self.assertTrue(seen)
        self.assertTrue(all(u.startswith("http://127.0.0.1:%d/" % self.fake.port) for u in seen))

    def test_processing_opens_no_non_loopback_socket(self):
        import socket
        real_connect = socket.socket.connect
        peers = []

        def guard(sock, addr):
            peers.append(addr)
            if isinstance(addr, tuple) and addr[0] not in ("127.0.0.1", "::1"):
                raise AssertionError("non-loopback connection attempted: %r" % (addr,))
            return real_connect(sock, addr)
        with mock.patch.object(socket.socket, "connect", guard):
            self.assertEqual(self.pipe().process(self.src).status, "done")
        self.assertTrue(peers)

    def test_log_and_job_registry_contain_no_meeting_content(self):
        self.pipe().process(self.src)
        self.fake.bad_json_remaining = 99
        p = synthetic.write(self.cfg.transcripts / "Confidential merger talk.md", synthetic.make(9))
        with self.assertRaises(ollama.LLMError):
            self.pipe().process(p)
        log = (self.cfg.logs / "lma.log").read_text()
        self.assertIn("job_done", log)
        self.assertIn("job_failed", log)
        for secret in ("ratchet", "hybrid", "Speaker 2", "Call Recording", "Confidential", "merger", "calibration"):
            self.assertNotIn(secret, log)
        self.assertEqual((self.cfg.logs / "lma.log").stat().st_mode & 0o777, 0o600)

    def test_privacy_report_runs_and_flags_synced_folder(self):
        rows = privacy.report(self.cfg)
        titles = {t: s for s, t, d in rows}
        self.assertEqual(titles["Summarizer endpoint"], privacy.PASS)
        self.assertEqual(titles["Data folder location"], privacy.PASS)
        self.assertEqual(titles["Filesystem permissions"], privacy.PASS)
        cloud = Path(tempfile.mkdtemp()) / "Library/CloudStorage/Dropbox/meetings"
        bad = config.Config(dict(self.cfg.values, data_dir=str(cloud)), "test")
        self.assertEqual({t: s for s, t, d in privacy.report(bad)}["Data folder location"], privacy.FAIL)

    def test_retention_lists_but_never_deletes_without_confirmation(self):
        self.pipe().process(self.src)
        old = synthetic.write(self.cfg.transcripts / "old.md", synthetic.make(5), age=90 * 86400)
        self.assertEqual(privacy.retention_candidates(self.cfg, 30), [old])
        code, out = self.run_cli("retention", "--days", "30")   # stdin is not a TTY in tests
        self.assertIn("nothing deleted", out.lower())
        self.assertTrue(old.exists())
        code, out = self.run_cli("retention")
        self.assertIn("keep everything", out)


if __name__ == "__main__":
    unittest.main()


class GlossaryStaysOutOfTheModel(unittest.TestCase):
    """The glossary corrects transcript text. Its terms must never be handed to the model,
    which once wrote about them in a meeting where nobody had mentioned them."""

    def test_no_prompt_contains_a_glossary_term(self):
        import inspect
        from meetingai import pipeline, prompts
        src = inspect.getsource(pipeline.Pipeline._extract)
        self.assertNotIn("glossary_terms", src)
        self.assertNotIn("CORRECT SPELLINGS", src + inspect.getsource(prompts))


class Archive(unittest.TestCase):
    def test_archive_flag_round_trip_and_forget(self):
        import tempfile
        from meetingai import config, library
        with tempfile.TemporaryDirectory() as d:
            os.environ["LMA_DATA_DIR"] = d
            try:
                cfg = config.load()
                cfg.ensure_dirs()
                self.assertEqual(library.archived(cfg), [])
                library.set_archived(cfg, "abc", True)
                library.set_archived(cfg, "abc", True)
                self.assertEqual(library.archived(cfg), ["abc"])
                library.forget(cfg, "abc")
                self.assertEqual(library.archived(cfg), [])
            finally:
                del os.environ["LMA_DATA_DIR"]
