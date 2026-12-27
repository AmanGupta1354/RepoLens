"""The HTTP API. Every request needs a session token, except the login."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from library import auth, fines, loans, reservations
from library.database import connect, create_tables


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    create_tables()
    yield


app = FastAPI(title="Library", lifespan=lifespan)
bearer = HTTPBearer()


class Login(BaseModel):
    email: str
    password: str


class Book(BaseModel):
    book_id: int


def current_member(credentials: HTTPAuthorizationCredentials = Depends(bearer)) -> int:
    with connect() as connection:
        member_id = auth.member_of(connection, credentials.credentials)
    if member_id is None:
        raise HTTPException(401, "Please log in.")
    return member_id


@app.exception_handler(loans.Refused)
def refused(request: Request, problem: loans.Refused) -> JSONResponse:
    return JSONResponse({"detail": str(problem)}, status_code=409)


@app.post("/login")
def log_in(login: Login) -> dict:
    with connect() as connection:
        token = auth.log_in(connection, login.email, login.password)
    if token is None:
        raise HTTPException(401, "Wrong email or password.")
    return {"token": token}


@app.post("/logout", status_code=204)
def log_out(credentials: HTTPAuthorizationCredentials = Depends(bearer)) -> None:
    with connect() as connection:
        auth.log_out(connection, credentials.credentials)


@app.get("/loans")
def my_loans(member_id: int = Depends(current_member)) -> list[dict]:
    with connect() as connection:
        return loans.open_loans(connection, member_id)


@app.post("/loans", status_code=201)
def borrow(book: Book, member_id: int = Depends(current_member)) -> dict:
    with connect() as connection:
        return {"loan_id": loans.borrow(connection, member_id, book.book_id, date.today())}


@app.post("/loans/{loan_id}/renew")
def renew(loan_id: int, member_id: int = Depends(current_member)) -> dict:
    with connect() as connection:
        return {"due_on": loans.renew(connection, member_id, loan_id, date.today())}


@app.post("/loans/{loan_id}/return")
def give_back(loan_id: int, member_id: int = Depends(current_member)) -> dict:
    with connect() as connection:
        fine = loans.give_back(connection, loan_id, member_id, date.today())
    return {"fine_cents": fine, "message": fines.describe(fine)}


@app.get("/reservations")
def my_reservations(member_id: int = Depends(current_member)) -> list[dict]:
    with connect() as connection:
        return reservations.of_member(connection, member_id)


@app.post("/reservations", status_code=201)
def reserve(book: Book, member_id: int = Depends(current_member)) -> dict:
    try:
        with connect() as connection:
            return {"reservation_id": reservations.reserve(connection, member_id, book.book_id)}
    except reservations.AlreadyReserved:
        raise HTTPException(409, "This book does not exist, or you have already reserved it.") from None


@app.delete("/reservations/{reservation_id}", status_code=204)
def cancel(reservation_id: int, member_id: int = Depends(current_member)) -> None:
    with connect() as connection:
        found = reservations.cancel(connection, reservation_id)
    if not found:
        raise HTTPException(404, "There is no such reservation.")
