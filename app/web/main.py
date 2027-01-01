"""The web app: sign-in, approvals and the screens.

    python -m uvicorn app.web.main:app
"""

import hashlib
import hmac
import logging
import os
import secrets
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote

import psycopg
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as AnyHTTPException
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.sessions import SessionMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.db.connection import Connection, connect, load_env
from app.db.passwords import check_password, hash_password
from app.fraud import score
from app.private_logs import start_logs
from app.types import Row
from app.web import corrections, method, page_data, site
from app.web.events import router as events_router

load_env()
start_logs(logging.WARNING)
SESSION_SECRET = os.environ.get("SESSION_SECRET", "")
if len(SESSION_SECRET) < 16:
    raise RuntimeError("SESSION_SECRET in .env is missing or too short. Use 32 random characters or more.")

HERE = Path(__file__).parent
SECURE = os.environ.get("COOKIE_SECURE") == "1"  # set it where the site runs on https
SESSION_HOURS = 12
TRIES, TRIES_PER_IP, SIGN_UPS, WINDOW = 5, 30, 10, "15 minutes"  # one office shares one IP, so that limit is higher
TRIES_PER_EMAIL = 50  # from all addresses together, against an attacker who has many
KNOWN_DAYS = 90
MOST_BYTES = 1_000_000  # of one request. The longest event, a new bank document, is about 50,000
log = logging.getLogger("security")
MACHINE_PATHS = ("/events", "/health")  # these answer JSON, never a page
NO_USER_HASH = hash_password(secrets.token_hex())  # so a wrong email takes as long as a wrong password

app = FastAPI(title="Golden Hour", docs_url=None, redoc_url=None, openapi_url=None)


class BodyLimit:
    """Stops reading a request that is too big. FastAPI reads all of it before our code checks a key or a form."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        size = 0

        async def receive_some() -> Message:
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > MOST_BYTES:
                raise HTTPException(413, "Too big")
            return message

        await self.app(scope, receive_some, send)


app.add_middleware(BodyLimit)  # the first one added is the closest to the routes, so its error becomes a page or JSON
# The cookie is signed, HttpOnly and SameSite=Lax.
app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET, session_cookie="golden_hour",
                   max_age=SESSION_HOURS * 60 * 60, same_site="lax", https_only=SECURE)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

app.include_router(events_router)


@app.middleware("http")
async def safety_headers(request: Request, call_next: RequestResponseEndpoint) -> Response:
    response = await call_next(request)
    response.headers.setdefault("Content-Security-Policy", site.POLICY)  # a built page brings its own, with script hashes
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if SECURE:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.url.path.startswith("/_next/static/") and response.status_code == 200:
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"  # the name changes with the content
    elif not request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-store"
    return response


# --- Who is signed in ----------------------------------------------------------------------

class NotSignedIn(Exception):
    pass


class NotAllowed(Exception):
    """Signed in, but waiting for approval, or suspended."""

    def __init__(self, viewer: Row) -> None:
        self.viewer = viewer


def read_viewer(request: Request) -> Row | None:
    """The signed-in user, read from the database on every request, or None."""
    token = request.session.get("token")
    if not token:
        return None
    with connect() as db:
        return db.execute(
            "SELECT u.id, u.email, u.role, u.bank, u.approved, b.status AS bank_status,"
            "       EXISTS (SELECT 1 FROM runs WHERE run_key = 'SAMPLE') AS sample_loaded"
            "  FROM sessions s JOIN users u ON u.id = s.user_id LEFT JOIN banks b ON b.bank = u.bank"
            " WHERE s.token_hash = %s AND s.created_at_real > now() - make_interval(hours => %s)",
            [token_hash(token), SESSION_HOURS]).fetchone()


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Connection, request: Request, user_id: int) -> None:
    request.session.clear()
    request.session["token"] = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE created_at_real < now() - make_interval(hours => %s)", [SESSION_HOURS])
    db.execute("INSERT INTO sessions (token_hash, user_id) VALUES (%s, %s)",
               [token_hash(request.session["token"]), user_id])


def caller_ip(request: Request) -> str:
    """The visitor's address. uvicorn takes the last one in X-Forwarded-For, and only from nginx on this server.
    So nginx must add the real one at the end: proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    Without that line, a visitor can send any address here, or all visitors share one."""
    return request.client.host if request.client else "unknown"


def browser_mark(email: str) -> str:
    """What a browser keeps after it signed in with this email. Only we can make it."""
    return hmac.new(SESSION_SECRET.encode(), f"known browser {email}".encode(), "sha256").hexdigest()


def is_known(request: Request, email: str) -> bool:
    mark = browser_mark(email)
    return hmac.compare_digest(request.cookies.get(f"known_{mark[:12]}", "").encode(), mark.encode())


def remember_browser(response: RedirectResponse, email: str) -> RedirectResponse:
    mark = browser_mark(email)
    response.set_cookie(f"known_{mark[:12]}", mark, max_age=KNOWN_DAYS * 24 * 60 * 60, httponly=True, samesite="lax", secure=SECURE)
    return response


def too_many_tries(db: Connection, ip: str, what: str, limit: int, known: bool = False) -> bool:
    """`what` is an email, 'sign-up', or the mark of a known browser. Nobody else has that mark, so a stranger
    who uses up the tries of an email or of a shared address does not lock out its owner."""
    db.execute("DELETE FROM door_tries WHERE at_real < now() - %s::interval", [WINDOW])
    tries = db.execute("SELECT count(*) FILTER (WHERE ip = %(ip)s) AS from_ip, count(*) FILTER (WHERE what = %(what)s) AS anywhere,"
                       "       count(*) FILTER (WHERE ip = %(ip)s AND what = %(what)s) AS same FROM door_tries",
                       {"ip": ip, "what": what}).fetchone() or {}  # count(*) always gives a row
    if known:
        return tries["anywhere"] >= limit
    return (tries["same"] >= limit or tries["from_ip"] >= TRIES_PER_IP
            or what != "sign-up" and tries["anywhere"] >= TRIES_PER_EMAIL)


def signed_in(request: Request) -> Row:
    viewer = read_viewer(request)
    if viewer is None:
        raise NotSignedIn()
    if not page_data.may_see(viewer):
        raise NotAllowed(viewer)
    request.state.viewer = viewer
    return viewer


def admin_only(viewer: Annotated[Row, Depends(signed_in)]) -> Row:
    if not page_data.is_admin(viewer):
        raise HTTPException(404)
    return viewer


def officer_only(viewer: Annotated[Row, Depends(signed_in)]) -> Row:
    if page_data.is_admin(viewer):
        raise HTTPException(404)
    return viewer


Viewer = Annotated[Row, Depends(signed_in)]
Admin = Annotated[Row, Depends(admin_only)]
Officer = Annotated[Row, Depends(officer_only)]


def csrf_token(request: Request) -> str:
    """A random value kept in the signed cookie and repeated in every form."""
    return request.session.setdefault("csrf", secrets.token_urlsafe(24))


def check_csrf(request: Request, csrf: Annotated[str, Form()] = "") -> None:
    expected = request.session.get("csrf", "")
    if not expected or not hmac.compare_digest(expected.encode(), csrf.encode()):
        raise HTTPException(403, "This form is out of date. Go back, reload the page and try again.")


CSRF = [Depends(check_csrf)]


# --- Pages and errors ----------------------------------------------------------------------

OUTCOMES = {
    "RECOVERED": "All the stolen money is frozen",
    "PARTIAL": "Part of the stolen money is frozen",
    "LOST": "The money could not be saved",
    "REJECTED": "Refused: we did not act on this",
    "DUPLICATE": "Already covered by another case",
    "RELEASED": "A wrong freeze was lifted",
    "RELEASE_REFUSED": "Release refused: the freeze stays",
}


def sureness(confidence: int | None) -> str:
    """The bars in docs/decision.md, section 2, in plain words."""
    if confidence is None:
        return "Not scored yet"
    if confidence >= score.STRONG_BAR:
        return "Strong signs of theft"
    if confidence >= 65:
        return "Enough signs to freeze, not certain"
    if confidence >= 50:
        return "Likely theft, not certain"
    if confidence >= 30:
        return "Weak signs of theft"
    return "Little or no sign of theft"


templates = Jinja2Templates(directory=HERE / "templates")  # autoescape is on for .html
templates.env.filters["taka"] = lambda amount: f"{amount or 0:,} Tk"
templates.env.filters["usd"] = lambda cost: f"${cost:.4f}"
templates.env.filters["words"] = page_data.words
templates.env.filters["outcome"] = lambda code: OUTCOMES.get(code, page_data.words(code))
templates.env.filters["sureness"] = sureness


def page(request: Request, name: str, status_code: int = 200, **data: Any) -> Response:
    data["viewer"] = getattr(request.state, "viewer", None)
    data["csrf"] = csrf_token(request)
    built = site.page(request, name, status_code, data)  # the new front end, if it was built
    if built:
        return built
    return templates.TemplateResponse(request, name, data, status_code=status_code)


def go(path: str) -> RedirectResponse:
    return RedirectResponse(path, status_code=303)


@app.exception_handler(NotSignedIn)
def ask_to_sign_in(request: Request, error: NotSignedIn) -> RedirectResponse:
    return go("/login")


@app.exception_handler(NotAllowed)
def show_waiting(request: Request, error: NotAllowed) -> Response:
    suspended = error.viewer["bank_status"] == "SUSPENDED"
    return page(request, "waiting.html", 403, user=error.viewer, suspended=suspended)


@app.exception_handler(AnyHTTPException)
async def show_error(request: Request, error: AnyHTTPException) -> Response:
    if request.url.path in MACHINE_PATHS:
        return await http_exception_handler(request, error)
    title, text = {
        403: ("This was not allowed", error.detail),
        404: ("We could not find that page", "It does not exist, or it is not one of your bank's cases."),
        413: ("That is too much text", "Go back, make it shorter and try again."),
    }.get(error.status_code, ("That did not work", "Go back and try again."))
    return page(request, "error.html", error.status_code, title=title, text=text)


@app.exception_handler(psycopg.DataError)
def show_bad_input(request: Request, error: psycopg.DataError) -> Response:
    """Text that PostgreSQL cannot store, such as a zero byte, or a number that is far too big."""
    return page(request, "error.html", 422, title="That did not work", text="The form or the address has text we cannot use.")


@app.exception_handler(psycopg.OperationalError)
def show_database_down(request: Request, error: psycopg.OperationalError) -> Response:
    if request.url.path in MACHINE_PATHS:
        return JSONResponse({"ok": False, "database": False}, status_code=503)
    return page(request, "error.html", 503, title="We cannot reach the records right now",
                text="Nothing is lost. Wait a few seconds and reload this page.")


# --- Sign-in and sign-up -------------------------------------------------------------------

@app.get("/")
def home(viewer: Viewer) -> Response:
    return go("/admin" if page_data.is_admin(viewer) else "/cases")


@app.get("/login")
def login_form(request: Request) -> Response:
    return page(request, "login.html", errors={}, email="")


@app.post("/login", dependencies=CSRF)
def login(request: Request, email: Annotated[str, Form()] = "", password: Annotated[str, Form()] = "") -> Response:
    email = email.strip().lower()
    ip, known = caller_ip(request), is_known(request, email)
    what = browser_mark(email) if known else email[:200]
    with connect() as db:
        if too_many_tries(db, ip, what, TRIES, known):
            log.warning("sign-in blocked, too many tries: ip=%s", ip)
            return page(request, "login.html", 429, email=email,
                        errors={"password": "Too many wrong tries. Wait 15 minutes, then try again."})
        user = db.execute("SELECT id, password_hash FROM users WHERE email = %s", [email]).fetchone()
        if not check_password(password[:201], user["password_hash"] if user else NO_USER_HASH) or not user:
            db.execute("INSERT INTO door_tries (ip, what) VALUES (%s, %s)", [ip, what])
            log.warning("sign-in failed: ip=%s", ip)
            return page(request, "login.html", 422, email=email,
                        errors={"password": "The email or the password is wrong."})
        db.execute("DELETE FROM door_tries WHERE ip = %s AND what = %s", [ip, what])
        start_session(db, request, user["id"])
    log.warning("signed in: user=%s ip=%s", user["id"], ip)
    return remember_browser(go("/"), email)


@app.post("/logout", dependencies=CSRF)
def logout(request: Request) -> RedirectResponse:
    """Ends the session on the server too, so a copied cookie is worth nothing."""
    with connect() as db:
        db.execute("DELETE FROM sessions WHERE token_hash = %s", [token_hash(request.session.get("token", ""))])
    request.session.clear()
    return go("/login")


def bank_codes() -> list[str]:
    with connect() as db:
        return [row["bank"] for row in db.execute("SELECT bank FROM banks ORDER BY bank").fetchall()]


@app.get("/signup")
def signup_form(request: Request) -> Response:
    return page(request, "signup.html", errors={}, email="", bank="", banks=bank_codes())


@app.post("/signup", dependencies=CSRF)
def signup(request: Request, email: Annotated[str, Form()] = "", password: Annotated[str, Form()] = "",
           bank: Annotated[str, Form()] = "") -> Response:
    email = email.strip().lower()
    banks = bank_codes()
    errors, user = {}, None
    if "@" not in email or len(email) > 200:
        errors["email"] = "Write a full email address, such as officer@bank.com."
    if not 8 <= len(password) <= 200:
        errors["password"] = "Use at least 8 characters."
    if bank not in banks:
        errors["bank"] = "Choose your bank."
    if not errors:
        with connect() as db:
            if too_many_tries(db, caller_ip(request), "sign-up", SIGN_UPS):
                return page(request, "signup.html", 429, email=email, bank=bank, banks=banks,
                            errors={"email": "Too many sign-ups from here. Wait 15 minutes, then try again."})
            db.execute("INSERT INTO door_tries (ip, what) VALUES (%s, 'sign-up')", [caller_ip(request)])
            user = db.execute(
                "INSERT INTO users (email, password_hash, role, bank) VALUES (%s, %s, 'OFFICER', %s)"
                " ON CONFLICT (email) DO NOTHING RETURNING id", [email, hash_password(password), bank]).fetchone()
            if user:
                # Only a bank that never asked becomes PENDING. A suspended bank stays suspended.
                db.execute("UPDATE banks SET status = 'PENDING' WHERE bank = %s AND status = 'NONE'", [bank])
                start_session(db, request, user["id"])
            else:
                errors["email"] = "This email already has an account. Sign in instead."
    if errors or not user:
        return page(request, "signup.html", 422, errors=errors, email=email, bank=bank, banks=banks)
    return remember_browser(go("/cases"), email)


# --- Admin ---------------------------------------------------------------------------------

@app.get("/admin")
def admin(request: Request, viewer: Admin) -> Response:
    overview = page_data.admin_overview()
    for bank in overview["banks"]:
        bank["waiting"] = [u for u in overview["users"] if u["bank"] == bank["bank"] and not u["approved"]]
    return page(request, "admin.html", cases=page_data.list_cases(viewer), **overview)


@app.post("/admin/banks/{bank}/approve", dependencies=CSRF)
def approve_bank(bank: str, viewer: Admin) -> RedirectResponse:
    """Opens the portal for the bank, and lets nobody new in. The admin approves each officer by name."""
    with connect() as db:
        if db.execute("UPDATE banks SET status = 'APPROVED' WHERE bank = %s", [bank]).rowcount == 0:
            raise HTTPException(404)
    log.warning("bank approved: bank=%s by user=%s", bank, viewer["id"])
    return go("/admin")


@app.post("/admin/banks/{bank}/suspend", dependencies=CSRF)
def suspend_bank(bank: str, viewer: Admin) -> RedirectResponse:
    with connect() as db:
        if db.execute("UPDATE banks SET status = 'SUSPENDED' WHERE bank = %s", [bank]).rowcount == 0:
            raise HTTPException(404)
    log.warning("bank suspended: bank=%s by user=%s", bank, viewer["id"])
    return go("/admin")


@app.post("/admin/users/{user_id}/approve", dependencies=CSRF)
def approve_user(user_id: int, viewer: Admin) -> RedirectResponse:
    """Lets in this one person. If their bank is waiting too, the same click approves the bank."""
    with connect() as db:
        officer = db.execute("UPDATE users SET approved = true WHERE id = %s AND role = 'OFFICER' RETURNING bank",
                             [user_id]).fetchone()
        if officer is None:
            raise HTTPException(404)
        db.execute("UPDATE banks SET status = 'APPROVED' WHERE bank = %s AND status = 'PENDING'", [officer["bank"]])
    log.warning("officer approved: user=%s bank=%s by user=%s", user_id, officer["bank"], viewer["id"])
    return go("/admin")


# --- Cases, messages and documents ---------------------------------------------------------

@app.get("/cases")
def cases(request: Request, viewer: Viewer) -> Response:
    return page(request, "cases.html", cases=page_data.list_cases(viewer))


def case_page(request: Request, viewer: Row, run_key: str, case_id: str, status_code: int = 200,
              **form: Any) -> Response:
    found = page_data.get_case(viewer, run_key, case_id)
    if found is None:
        raise HTTPException(404)
    return page(request, "case.html", status_code, case=found, form=form,
                corrections=corrections.for_case(viewer, run_key, case_id))


@app.get("/cases/{run_key}/{case_id}")
def case(request: Request, viewer: Viewer, run_key: str, case_id: str) -> Response:
    return case_page(request, viewer, run_key, case_id)


@app.post("/cases/{run_key}/{case_id}/corrections", dependencies=CSRF)
def correct(request: Request, viewer: Viewer, run_key: str, case_id: str, account_id: Annotated[str, Form()] = "",
            verdict: Annotated[str, Form()] = "", why: Annotated[str, Form()] = "") -> Response:
    """An officer marks the decision on an account of their own bank as wrong. No case waits for this."""
    why = why.strip()
    if not corrections.may_correct(viewer, run_key, case_id, account_id):
        raise HTTPException(404)
    errors = corrections.errors(verdict, why)
    if errors:
        return case_page(request, viewer, run_key, case_id, 422, account_id=account_id, verdict=verdict, why=why, errors=errors)
    corrections.save(viewer, run_key, case_id, account_id, verdict, why)
    log.warning("decision corrected: case=%s verdict=%s by user=%s", case_id, verdict, viewer["id"])
    return go(f"/cases/{quote(run_key, safe='')}/{quote(case_id, safe='')}#correct-{quote(account_id, safe='')}")


@app.post("/cases/{run_key}/{case_id}/corrections/{correction_id}/take-back", dependencies=CSRF)
def take_back_correction(viewer: Viewer, run_key: str, case_id: str, correction_id: int) -> RedirectResponse:
    if not corrections.take_back(viewer, run_key, case_id, correction_id):
        raise HTTPException(404)
    log.warning("correction taken back: case=%s correction=%s by user=%s", case_id, correction_id, viewer["id"])
    return go(f"/cases/{quote(run_key, safe='')}/{quote(case_id, safe='')}#steps-title")


@app.get("/messages")
def messages(request: Request, viewer: Viewer) -> Response:
    return page(request, "messages.html", messages=page_data.list_messages(viewer))


@app.get("/documents")
def documents(request: Request, viewer: Viewer, read: str = "") -> Response:
    """The list, or the text of one document with ?read=ID."""
    document = page_data.get_document(viewer, read) if read else None
    if read and document is None:
        raise HTTPException(404)
    return page(request, "documents.html", document=document,
                documents=[] if document else page_data.list_documents(viewer))


@app.get("/method")
def how_we_decide(request: Request, viewer: Viewer) -> Response:
    bars = {"freeze": score.FREEZE_BAR, "temporary": score.TEMPORARY_BAR, "ask": score.ASK_BAR, "no_sign": score.NO_SIGN_CAP,
            "review": score.REVIEW_LIMIT}
    return page(request, "method.html", bars=bars, theft=method.THEFT, account=method.ACCOUNT, design=method.DESIGN,
                tried=method.BARS, sources=method.SOURCES)


# --- Notices. Every query names the officer's own bank. ------------------------------------

def notice_errors(title: str, body: str) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not 1 <= len(title) <= 200:
        errors["title"] = "Write a title of 1 to 200 characters."
    if not 1 <= len(body) <= 5000:
        errors["body"] = "Write the notice in 1 to 5,000 characters."
    return errors


def notices_page(request: Request, viewer: Row, status_code: int = 200, **form: Any) -> Response:
    shown = {"edit_id": None, "title": "", "body": "", "errors": {}, **form}
    return page(request, "notices.html", status_code, notices=page_data.list_notices(viewer), form=shown)


@app.get("/notices")
def notices(request: Request, viewer: Officer) -> Response:
    return notices_page(request, viewer)


@app.post("/notices", dependencies=CSRF)
def add_notice(request: Request, viewer: Officer, title: Annotated[str, Form()] = "",
               body: Annotated[str, Form()] = "") -> Response:
    title, body = title.strip(), body.strip()
    errors = notice_errors(title, body)
    if errors:
        return notices_page(request, viewer, 422, title=title, body=body, errors=errors)
    with connect() as db:
        db.execute("INSERT INTO notices (bank, title, body) VALUES (%s, %s, %s)", [viewer["bank"], title, body])
    return go("/notices")


@app.post("/notices/{notice_id}", dependencies=CSRF)
def change_notice(request: Request, viewer: Officer, notice_id: int, title: Annotated[str, Form()] = "",
                  body: Annotated[str, Form()] = "") -> Response:
    title, body = title.strip(), body.strip()
    errors = notice_errors(title, body)
    if errors:
        return notices_page(request, viewer, 422, edit_id=notice_id, title=title, body=body, errors=errors)
    with connect() as db:
        changed = db.execute(
            "UPDATE notices SET title = %s, body = %s, updated_at_real = now() WHERE id = %s AND bank = %s",
            [title, body, notice_id, viewer["bank"]]).rowcount
    if not changed:
        raise HTTPException(404)
    return go("/notices")


@app.post("/notices/{notice_id}/delete", dependencies=CSRF)
def delete_notice(viewer: Officer, notice_id: int) -> RedirectResponse:
    with connect() as db:
        if db.execute("DELETE FROM notices WHERE id = %s AND bank = %s",
                      [notice_id, viewer["bank"]]).rowcount == 0:
            raise HTTPException(404)
    return go("/notices")


# --- The new front end: its data and its files. Last, because api.py uses the routes above. ---

from app.web import api  # noqa: E402

app.include_router(api.router)
app.include_router(site.router)
site.add_files(app)
