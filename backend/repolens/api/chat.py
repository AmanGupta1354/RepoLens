"""Ask questions about an analysed repository."""

import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from repolens.api.analyses import load_progress
from repolens.chat import chat
from repolens.db import Database
from repolens.llm.budget import BudgetExhausted
from repolens.llm.router import AllModelsFailed

router = APIRouter(prefix="/api/analyses")
log = logging.getLogger("repolens")


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


@router.get("/{analysis_id}/chat")
def get_chat(analysis_id: str, request: Request) -> list[dict]:
    load_progress(request.app.state.db, analysis_id)
    return chat.messages(request.app.state.db, analysis_id)


@router.post("/{analysis_id}/chat", status_code=201)
def ask_question(analysis_id: str, body: Question, request: Request) -> dict:
    db: Database = request.app.state.db
    stages = {stage["name"]: stage["status"] for stage in load_progress(db, analysis_id)["stages"]}
    if stages.get("index") != "done":
        raise HTTPException(409, "The code is not searchable yet. Wait for the search step to finish.")
    question = body.question.strip()
    if not question:
        raise HTTPException(422, "Write a question first.")
    try:
        return chat.ask(db, request.app.state.router, request.app.state.retriever, analysis_id, question)
    except (AllModelsFailed, BudgetExhausted) as error:
        log.warning("Chat failed: %s", error)
        raise HTTPException(503, "No chat model can answer right now. Wait a minute and try again.") from None
