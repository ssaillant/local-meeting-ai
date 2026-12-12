"""A minimal in-process stand-in for the Ollama HTTP API, bound to 127.0.0.1.

It behaves like a careless model on purpose: besides valid items it emits a
fabricated decision, a fabricated owner/deadline and an invalid citation, so
tests can prove the pipeline filters them out.
"""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

LINE = re.compile(r"^\[(\d{2}:\d{2}:\d{2})\] ([^:]+): (.*)$", re.M)
FAKE_DECISION = "Everyone unanimously agreed to relocate the whole project to Mars tomorrow morning"


class FakeOllama:
    def __init__(self, models=("qwen3.5:9b",)):
        self.models = list(models)
        self.requests = []
        self.bad_json_remaining = 0     # next N chat calls return invalid JSON
        self.fail_after_chunks = None   # raise HTTP 500 once N extractions succeeded
        self._extractions = 0
        self.truncate_over_lines = None  # sections longer than this hit the output limit
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, obj):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == "/api/version":
                    self._send(200, {"version": "0.0-fake"})
                elif self.path == "/api/tags":
                    self._send(200, {"models": [{"name": m, "model": m, "size": 1} for m in outer.models]})
                elif self.path == "/api/ps":
                    self._send(200, {"models": []})
                else:
                    self._send(404, {"error": "not found"})

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append((self.path, payload))
                if self.path == "/api/generate":
                    return self._send(200, {"done": True})
                if payload.get("model") not in outer.models:
                    return self._send(404, {"error": "model '%s' not found" % payload.get("model")})
                code, content = outer.answer(payload)
                if code != 200:
                    return self._send(code, {"error": content})
                reason = "stop"
                if content.startswith("TRUNCATED"):
                    reason, content = "length", '{"topics": [], "items": [{"type": "argu'
                self._send(200, {"message": {"role": "assistant", "content": content}, "done_reason": reason})

        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def chat_calls(self):
        return [p for path, p in self.requests if path == "/api/chat"]

    def answer(self, payload):
        user = payload["messages"][1]["content"]
        props = (payload.get("format") or {}).get("properties", {})
        if self.bad_json_remaining > 0:
            self.bad_json_remaining -= 1
            return 200, "this is not json {"
        if "items" in props:
            if self.fail_after_chunks is not None and self._extractions >= self.fail_after_chunks:
                return 500, "simulated failure"
            self._extractions += 1
            lines = LINE.findall(user.split("TRANSCRIPT SECTION:")[1])
            if self.truncate_over_lines is not None and len(lines) > self.truncate_over_lines:
                return 200, "TRUNCATED"
            items = []
            for n, (ts, spk, text) in enumerate(lines):
                w = text.split()
                if n % 3 == 0 and len(w) >= 8:
                    items.append({"type": "argument", "statement": "Point made at %s: %s" % (ts, " ".join(w[:6])),
                                  "reasoning": "as stated", "speaker": spk, "timestamp": ts,
                                  "quote": " ".join(w[:8]), "basis": "explicit"})
            ts, spk, text = lines[0]
            items.append({"type": "decision", "statement": "The group decided to move to Mars.",
                          "speaker": spk, "timestamp": ts, "quote": FAKE_DECISION, "basis": "explicit"})
            items.append({"type": "action_item", "statement": "Follow up on the first point.",
                          "speaker": "Wrong Label", "timestamp": "00:00:01", "quote": " ".join(text.split()[:8]),
                          "basis": "explicit", "owner": "Zebulon Quux", "due": "31 Smarch"})
            return 200, json.dumps({"topics": [{"title": "Topic at %s" % ts, "start": ts, "summary": "Summary."}],
                                    "items": items})
        if "topics" in props and "items" not in props:
            # Subject headings: a heading from the topic's first word, plus one shared heading.
            self.index_calls = getattr(self, "index_calls", 0) + 1
            rows = re.findall(r"^(\d+)\. (.*)$", user.split("TOPICS OF THIS MEETING:")[1], re.M)
            import hashlib      # a heading no other meeting will get
            lone = "Lone " + hashlib.md5(user.split("TOPICS OF THIS MEETING:")[1].encode()).hexdigest()[:6]
            return 200, json.dumps({"topics": [
                {"n": int(n), "headings": ["  speaker 2 ", "A heading that is far too long to be a heading at all", "Shared matters", "Shared matter", lone, "Third heading"]}
                for n, _ in rows]})
        if "verdict" in props:
            return 200, json.dumps({"verdict": "supported", "reason": "stated in excerpt"})
        if "You name meetings" in payload["messages"][0]["content"]:
            self.title_calls = getattr(self, "title_calls", 0) + 1
            return 200, 'Title: "Risk Thresholds: Absolute vs/or Relative."\nextra line'
        m = re.search(r"\[(\d{2}:\d{2}:\d{2}) ([^\]]+)\]", user)
        cite = m.group(0) if m else ""
        return 200, "### Topic\n\nA point was made %s. A dubious claim [23:59:59 Speaker 9].\n\n- Bullet %s" % (cite, cite)
