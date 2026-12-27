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


class FakeModels:
    """Set .notes, .summary, .architecture, .review or .chat to change an answer. An httpx.Response is sent as it is."""

    def __init__(self, settings):
        self.names = {model.id: name for name, model in settings.config.models.items()}
        self.requests, self.lock = [], threading.Lock()
        self.down: set[str] = set()  # names of models that answer with an error
        self.notes = lambda user: json.dumps(
            {"notes": [{"file": i, "note": f"Note for {i}"} for i in re.findall(r"=== (F\d+) ", user)]}
        )
        self.summary = lambda user: json.dumps(
            {
                "overview": [{"text": f"Sentence {n}.", "sources": [{"file": "F1", "start": 1, "end": 2}]} for n in "123"],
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
        self.review = lambda user: '{"findings": []}'
        self.chat = lambda user: "It adds one [app/tools.py:1-2]."

    def client(self):
        return httpx.Client(transport=httpx.MockTransport(self.answer))

    def answer(self, request):
        body = json.loads(request.content)
        name = self.names[body["model"]]
        with self.lock:
            self.requests.append((name, body))
        if name in self.down:
            return httpx.Response(400, json={"error": {"message": "DEGRADED"}})
        if "input" in body:
            data = [{"object": "embedding", "index": i, "embedding": vector_for(t)} for i, t in enumerate(body["input"])]
            data.reverse()  # providers may answer in any order
            del data[-1]["index"]  # Gemini leaves out the index when it is 0
            return httpx.Response(200, json={"object": "list", "model": "m", "data": data})
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        kinds = {
            "what each one is for": "notes", "overview of a code": "summary",
            "architecture diagram": "architecture", "find real defects": "review",
        }  # fmt: skip
        kind = next((kind for words, kind in kinds.items() if words in system), "chat")
        answer = getattr(self, kind)(user)
        return answer if isinstance(answer, httpx.Response) else reply(answer)

    def sent_text(self):
        """Everything that left this computer."""
        return "\n".join(json.dumps(body, ensure_ascii=False) for _, body in self.requests)
