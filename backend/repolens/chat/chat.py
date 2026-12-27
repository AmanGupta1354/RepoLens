"""Answers a question about the repository from code excerpts, with checked citations."""

import json

from repolens.chat.citations import MARKERS, check_citations
from repolens.db import Database, now
from repolens.llm.budget import Budget
from repolens.llm.prompting import load_prompt, wrap_untrusted
from repolens.llm.router import LlmRequest, LlmRouter
from repolens.search.chunks import Chunk
from repolens.search.keyword import key_words
from repolens.search.retrieve import Retriever, numbered

# Together about 5K tokens, which fits Groq's limit of 8K a minute.
CODE_TOKENS = 3500
HISTORY_CHARS = 2000
ANSWER_TOKENS = 700
MAX_WAIT_SECONDS = 3  # someone is waiting, so use the next model instead of queueing
NOT_FOUND = "The code I searched does not show an answer to this. Try naming a file, function or feature."


def ask(db: Database, router: LlmRouter, retriever: Retriever, analysis_id: str, question: str) -> dict:
    history = messages(db, analysis_id)
    budget = Budget.for_chat(analysis_id)
    search_for = question
    if history and len(key_words(question)) < 3:  # "and who calls it?" means nothing without the question before
        search_for = f"{history[-1]['question']}\n{question}"
    shown = retriever.find(analysis_id, search_for, budget, CODE_TOKENS)
    if not shown:
        return save(db, analysis_id, question, NOT_FOUND, [], answered=False, model="")

    prompt = load_prompt("chat")
    user = f"{describe_history(history)}Code excerpts:\n{wrap_untrusted(describe_code(shown))}\n\nQuestion: {question}"
    request = LlmRequest(
        "chat", prompt.version, prompt.text, user, max_output_tokens=ANSWER_TOKENS, max_wait=MAX_WAIT_SECONDS
    )
    reply = router.ask(request, budget)
    text, citations = check_citations(reply.text, shown)
    # Only at the start, because an answer may well mention a name such as HTTP_404_NOT_FOUND.
    answered = bool(citations) and not reply.text.lstrip().startswith("NOT_FOUND")
    if not answered:  # an answer without a real source is a guess, so do not show it
        text, citations = NOT_FOUND, []
    return save(db, analysis_id, question, text, citations, answered, reply.model)


def describe_code(chunks: list[Chunk]) -> str:
    return "\n\n".join(f"=== {c.path}{f' ({c.symbol})' if c.symbol else ''} ===\n{numbered(c)}" for c in chunks)


def describe_history(history: list[dict]) -> str:
    if not history:
        return ""
    turns = [f"Q: {m['question']}\nA: {MARKERS.sub('', m['answer'])[:600]}" for m in history[-3:]]
    return "Earlier in this chat:\n" + wrap_untrusted("\n".join(turns)[-HISTORY_CHARS:]) + "\n\n"


def messages(db: Database, analysis_id: str) -> list[dict]:
    with db.connect() as connection:
        rows = connection.execute(
            "SELECT id, question, answer, citations, answered, model FROM chat_messages WHERE analysis_id = ? ORDER BY id",
            (analysis_id,),
        ).fetchall()
    return [
        {**dict(row), "citations": json.loads(row["citations"]), "answered": bool(row["answered"])} for row in rows
    ]


def save(
    db: Database, analysis_id: str, question: str, answer: str, citations: list[dict], answered: bool, model: str
) -> dict:
    with db.connect() as connection:
        cursor = connection.execute(
            "INSERT INTO chat_messages (analysis_id, created_at, question, answer, citations, answered, model)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (analysis_id, now(), question, answer, json.dumps(citations), answered, model),
        )
    return {
        "id": cursor.lastrowid, "question": question, "answer": answer,
        "citations": citations, "answered": answered, "model": model,
    }  # fmt: skip
