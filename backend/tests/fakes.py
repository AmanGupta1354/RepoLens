"""A fake model server that answers by role, for tests of whole stages."""

import json
import re
import threading

import httpx

from test_router import reply


def vector_for(text):
    """A tiny stand-in for an embedding: texts that share these words end up close together."""
    text = text.lower()
    return [1.0 + text.count("password"), 1.0 + text.count("invoice"), 1.0 + text.count("weather")]


def verdict_on(user, verdict="holds", **changes):
    """An answer of the verifier that cites the first line it was asked about."""
    number = re.search(r"It is about F1, lines (\d+) to", user)[1]
    line = re.search(rf"^{number}\| .*$", user, re.M)[0]
    answer = {
        "reason": "With 0 it fails.", "evidence": [{"file": "F1", "line": line}],
        "trigger": "x = 0", "control": "x = 1", "verdict": verdict,
    }  # fmt: skip
    return answer | changes


def explain_first_line(user, text="It starts here."):
    """An explanation that cites the first line of the first file."""
    file_id = re.search(r"^=== (F\d+) ", user, re.M)[1]
    paragraph = {"text": text, "sources": [{"file": file_id, "start": 1, "end": 1}]}
    return {"facts": [], "in_short": paragraph, "sections": [{"heading": "How it works", "paragraphs": [paragraph]}]}


def one_chapter(user):
    """A plan with one chapter about all code files of the index."""
    files = re.findall(r"^(F\d+) ", user, re.M)
    chapter = {"title": "Adding numbers", "question": "How is one added?", "files": files}
    return {"about": "It adds numbers.", "uses": [], "methods": [], "chapters": [chapter]}


def short_story(**changes):
    said = [{"text": f"Sentence {n}.", "sources": [{"file": "F1", "start": 1, "end": 2}]} for n in "123"]
    named = [one | {"name": "Add"} for one in said]
    return {
        "overview": said, "problem": said[:1], "problem_is_stated": False, "features": named, "flow": named[:2], "ideas": [], "limits": [],
    } | changes  # fmt: skip


class FakeModels:
    """Set .notes, .outline, .explanation, .story, .summary, .architecture, .review, .verify or .chat to change an answer.
    An httpx.Response is sent as it is."""

    def __init__(self, settings):
        self.ids, self.names = {}, {}
        for name, model in settings.config.models.items():
            self.ids[name] = model.id
            self.names.setdefault(model.id, name)  # one model can have a second name with other settings
        self.requests, self.lock = [], threading.Lock()
        self.down: set[str] = set()  # names of models that answer with an error
        self.notes = lambda user: json.dumps(
            {"notes": [{"file": i, "note": f"Note for {i}"} for i in re.findall(r"=== (F\d+) ", user)]}
        )
        self.outline = lambda user: json.dumps(one_chapter(user))
        self.story = lambda user: json.dumps(short_story())
        self.summary = lambda user: json.dumps(
            {
                "stack": [{"text": "Python", "sources": [{"file": "F1"}]}],
                "setup": [], "modules": [], "reading_order": [{"file": "F1", "reason": "It starts here"}],
            }
        )  # fmt: skip
        self.architecture = lambda user: json.dumps(
            {
                "components": [
                    {"file": i, "label": f"Part {i}", "group": "Core"} for i in sorted(set(re.findall(r"\bF\d+\b", user)))
                ],
                "connections": [
                    {"source": a, "target": b, "label": "uses"} for a, b in re.findall(r"^(F\d+) -> (F\d+): ", user, re.M)
                ],
            }
        )
        self.explanation = lambda user: json.dumps(explain_first_line(user))
        self.review = lambda user: '{"findings": []}'
        self.verify = lambda user: json.dumps(verdict_on(user))
        self.chat = lambda user: "It adds one [app/tools.py:1-2]."

    def client(self):
        return httpx.Client(transport=httpx.MockTransport(self.answer))

    def answer(self, request):
        body = json.loads(request.content)
        name = self.names[body["model"]]
        with self.lock:
            self.requests.append((name, body))
        if body["model"] in {self.ids[one] for one in self.down}:
            return httpx.Response(400, json={"error": {"message": "DEGRADED"}})
        if "input" in body:
            data = [{"object": "embedding", "index": i, "embedding": vector_for(t)} for i, t in enumerate(body["input"])]
            data.reverse()  # providers may answer in any order
            del data[-1]["index"]  # Gemini leaves out the index when it is 0
            return httpx.Response(200, json={"object": "list", "model": "m", "data": data})
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        kinds = {
            "what each one is for": "notes", "plan the chapters": "outline", "write one chapter": "explanation",
            "opening page": "story", "technical overview": "summary", "architecture diagram": "architecture",
            "find real defects": "review",
            "try to disprove": "verify",
        }  # fmt: skip
        kind = next((kind for words, kind in kinds.items() if words in system), "chat")
        answer = getattr(self, kind)(user)
        return answer if isinstance(answer, httpx.Response) else reply(answer)

    def sent_text(self):
        """Everything that left this computer."""
        return "\n".join(json.dumps(body, ensure_ascii=False) for _, body in self.requests)


def sign_up(client, email="someone@example.com"):
    """Gives a test client an account. The client keeps the cookie, as a browser does."""
    answer = client.post("/api/account", json={"email": email, "password": "a good password"})
    assert answer.status_code == 201, answer.text
    return answer.json()
