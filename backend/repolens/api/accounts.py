"""Sign up, sign in, sign out, and what the account has used today."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from repolens.accounts import accounts, limits
from repolens.accounts.accounts import Account, AccountError
from repolens.db import Database
from repolens.settings import AccountLimits

router = APIRouter(prefix="/api/account")

COOKIE = "repolens_session"
TOO_MANY = "Too many wrong tries for this email address. Wait 15 minutes and try again."


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class NewPassword(Credentials):
    recovery_code: str = Field(max_length=50)


class Used(BaseModel):
    used: int
    limit: int


class AccountView(BaseModel):
    email: str
    analyses: Used
    questions: Used
    resets_at: str
    recovery_code: str | None = None  # only right after it was made


def signed_in(request: Request) -> Account:
    """Every route that needs an account depends on this."""
    account = accounts.account_of(request.app.state.db, request.cookies.get(COOKIE))
    if account is None:
        raise HTTPException(401, "Sign in to continue.")
    return account


def limits_of(request: Request) -> AccountLimits:
    return request.app.state.router.settings.config.accounts


def view(request: Request, account: Account, recovery_code: str | None = None) -> AccountView:
    db, most = request.app.state.db, limits_of(request)
    return AccountView(
        email=account.email,
        analyses=Used(used=limits.analyses_today(db, account.id), limit=most.analyses_per_day),
        questions=Used(used=limits.questions_today(db, account.id), limit=most.questions_per_day),
        resets_at=limits.next_day(),
        recovery_code=recovery_code,
    )


def remember(request: Request, response: Response, account: Account) -> None:
    """The cookie cannot be read by scripts, and other websites cannot use it."""
    response.set_cookie(
        COOKIE,
        accounts.open_session(request.app.state.db, account),
        max_age=accounts.SESSION_DAYS * 24 * 3600,
        path="/api",
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",  # on this computer there is no https
    )


@router.get("")
def get_account(request: Request) -> AccountView | None:
    """Null when nobody is signed in. That is a normal answer for the start page, not an error."""
    account = accounts.account_of(request.app.state.db, request.cookies.get(COOKIE))
    return view(request, account) if account else None


@router.post("", status_code=201)
def sign_up(body: Credentials, request: Request, response: Response) -> AccountView:
    try:
        account, code = accounts.sign_up(request.app.state.db, body.email, body.password)
    except AccountError as error:
        raise HTTPException(422, str(error)) from None
    remember(request, response, account)
    return view(request, account, code)


@router.post("/sign-in")
def sign_in(body: Credentials, request: Request, response: Response) -> AccountView:
    attempts = request.app.state.attempts
    if not attempts.begin(body.email):
        raise HTTPException(429, TOO_MANY)
    try:
        account = accounts.sign_in(request.app.state.db, body.email, body.password)
    except AccountError as error:
        raise HTTPException(422, str(error)) from None
    attempts.succeeded(body.email)
    remember(request, response, account)
    return view(request, account)


@router.post("/new-password")
def new_password(body: NewPassword, request: Request, response: Response) -> AccountView:
    attempts = request.app.state.attempts
    if not attempts.begin(body.email):
        raise HTTPException(429, TOO_MANY)
    try:
        account, code = accounts.reset_password(request.app.state.db, body.email, body.recovery_code, body.password)
    except AccountError as error:
        raise HTTPException(422, str(error)) from None
    attempts.succeeded(body.email)
    remember(request, response, account)
    return view(request, account, code)


@router.post("/sign-out", status_code=204)
def sign_out(request: Request, response: Response) -> None:
    db: Database = request.app.state.db
    if token := request.cookies.get(COOKIE):
        accounts.end_session(db, token)
    response.delete_cookie(COOKIE, path="/api", httponly=True, samesite="strict")


@router.get("/reports")
def get_reports(request: Request, account: Account = Depends(signed_in)) -> list[dict]:
    return limits.reports(request.app.state.db, account.id)
