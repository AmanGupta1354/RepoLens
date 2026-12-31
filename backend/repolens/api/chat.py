"""Ask questions about an analysed repository."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from repolens.accounts import limits
from repolens.accounts.accounts import Account
from repolens.api.accounts import limits_of, signed_in
from repolens.api.analyses import load_progress
from repolens.chat import chat
from repolens.db import Database
from repolens.llm.budget import BudgetExhausted
from repolens.llm.router import AllModelsFailed

router = APIRouter(prefix="/api/analyses", dependencies=[Depends(signed_in)])
log = logging.getLogger("repolens")


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


@router.get("/{analysis_id}/chat")
def get_chat(analysis_id: str, request: Request, account: Account = Depends(signed_in)) -> list[dict]:
    """Only the questions of this account. A report can be shared, a chat cannot."""
    load_progress(request.app.state.db, analysis_id)
    return chat.messages(request.app.state.db, analysis_id, account.id)


@router.post("/{analysis_id}/chat", status_code=201)
def ask_question(
    analysis_id: str, body: Question, request: Request, account: Account = Depends(signed_in)
) -> dict:
    db: Database = request.app.state.db
    stages = {stage["name"]: stage["status"] for stage in load_progress(db, analysis_id)["stages"]}
    if stages.get("index") != "done":
        raise HTTPException(409, "The code is not searchable yet. Wait for the search step to finish.")
    question = body.question.strip()
    if not question:
        raise HTTPException(422, "Write a question first.")
    most = limits_of(request).questions_per_day
    if not limits.take_question(db, account.id, most):
        raise HTTPException(429, f"You have used your {most} questions for today. {limits.STARTS_AGAIN}")
    try:
        return chat.ask(db, request.app.state.router, request.app.state.retriever, analysis_id, question, account.id)
    except Exception as error:
        limits.give_back_question(db, account.id)
        if not isinstance(error, (AllModelsFailed, BudgetExhausted)):
            raise
        log.warning("Chat failed: %s", error)
        raise HTTPException(503, "No chat model can answer right now. Wait a minute and try again.") from None
