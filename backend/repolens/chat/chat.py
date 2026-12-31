"""Answers a question about the repository from its code and from the checked report, with checked citations."""

import json

from repolens.chat.citations import MARKERS, check_citations
from repolens.chat.statements import CONCLUDED, describe_statements, load_statements, pick_statements
from repolens.db import Database, now
from repolens.llm.budget import Budget
from repolens.llm.prompting import load_prompt, wrap_untrusted
from repolens.llm.router import LlmRequest, LlmRouter
from repolens.search.chunks import Chunk
from repolens.search.keyword import key_words
from repolens.search.retrieve import Retriever, numbered

# With the answer these must fit Groq's limit of 8K tokens a minute. Code has about 1.4 times the tokens we estimate.
CODE_TOKENS = 2700
STATEMENT_TOKENS = 1400
HISTORY_CHARS = 2000
ANSWER_TOKENS = 700
MAX_WAIT_SECONDS = 3  # someone is waiting, so use the next model instead of queueing
NOT_FOUND = "The code I searched does not show an answer to this. Try naming a file, function or feature."


def ask(
    db: Database, router: LlmRouter, retriever: Retriever, analysis_id: str, question: str, account_id: str | None = None
) -> dict:
    """The evaluation asks without an account."""
    history = messages(db, analysis_id, account_id)
    budget = Budget.for_chat(analysis_id)
    search_for = question
    if history and len(key_words(question)) < 3:  # "and who calls it?" means nothing without the question before
        search_for = f"{history[-1]['question']}\n{question}"
    shown = retriever.find(analysis_id, search_for, budget, CODE_TOKENS)
    statements = pick_statements(load_statements(db, analysis_id), search_for, STATEMENT_TOKENS)
    if not shown and not statements:
        return save(db, analysis_id, question, NOT_FOUND, [], answered=False, model="", account_id=account_id)

    prompt = load_prompt("chat")
    user = (
        f"{describe_history(history)}Statements from the report:\n{wrap_untrusted(describe_statements(statements) or '(none)')}\n\n"
        f"Code excerpts:\n{wrap_untrusted(describe_code(shown) or '(none)')}\n\nQuestion: {question}"
    )
    request = LlmRequest(
        "chat", prompt.version, prompt.text, user, max_output_tokens=ANSWER_TOKENS, max_wait=MAX_WAIT_SECONDS
    )
    reply = router.ask(request, budget)
    # Lines count as shown if the model saw them, or if they are behind a statement that it saw.
    places = [place for one in statements for place in one.places]
    text, citations = check_citations(reply.text.replace(CONCLUDED, ""), shown + places)
    # Only at the start, because an answer may well mention a name such as HTTP_404_NOT_FOUND.
    answered = bool(citations) and not reply.text.lstrip().startswith("NOT_FOUND")
    if not answered:  # an answer without a real source is a guess, so do not show it
        text, citations = NOT_FOUND, []
    return save(db, analysis_id, question, text, citations, answered, reply.model, account_id)


def describe_code(chunks: list[Chunk]) -> str:
    return "\n\n".join(f"=== {c.path}{f' ({c.symbol})' if c.symbol else ''} ===\n{numbered(c)}" for c in chunks)


def describe_history(history: list[dict]) -> str:
    if not history:
        return ""
    turns = [f"Q: {m['question']}\nA: {MARKERS.sub('', m['answer'])[:600]}" for m in history[-3:]]
    return "Earlier in this chat:\n" + wrap_untrusted("\n".join(turns)[-HISTORY_CHARS:]) + "\n\n"


def messages(db: Database, analysis_id: str, account_id: str | None = None) -> list[dict]:
    with db.connect() as connection:
        rows = connection.execute(
            "SELECT id, question, answer, citations, answered, model FROM chat_messages"
            " WHERE analysis_id = ? AND account_id IS ? ORDER BY id",
            (analysis_id, account_id),
        ).fetchall()
    return [
        {**dict(row), "citations": json.loads(row["citations"]), "answered": bool(row["answered"])} for row in rows
    ]


def save(
    db: Database, analysis_id: str, question: str, answer: str, citations: list[dict], answered: bool, model: str,
    account_id: str | None,
) -> dict:  # fmt: skip
    with db.connect() as connection:
        cursor = connection.execute(
            "INSERT INTO chat_messages (analysis_id, created_at, question, answer, citations, answered, model, account_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (analysis_id, now(), question, answer, json.dumps(citations), answered, model, account_id),
        )
    return {
        "id": cursor.lastrowid, "question": question, "answer": answer,
        "citations": citations, "answered": answered, "model": model,
    }  # fmt: skip
