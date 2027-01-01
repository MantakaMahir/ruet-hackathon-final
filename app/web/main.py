"""The web app: sign-in, approvals and the screens.

    python -m uvicorn app.web.main:app
"""

import hmac
import os
import secrets
from pathlib import Path
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as AnyHTTPException
from starlette.middleware.sessions import SessionMiddleware

from app.db.connection import connect, load_env
from app.db.passwords import check_password, hash_password
from app.web import page_data
from app.web.events import router as events_router

load_env()
SESSION_SECRET = os.environ.get("SESSION_SECRET", "")
if len(SESSION_SECRET) < 16:
    raise RuntimeError("SESSION_SECRET in .env is missing or too short. Use 32 random characters or more.")

HERE = Path(__file__).parent
MACHINE_PATHS = ("/events", "/health")  # these answer JSON, never a page
NO_USER_HASH = hash_password(secrets.token_hex())  # so a wrong email takes as long as a wrong password

app = FastAPI(title="Golden Hour", docs_url=None, redoc_url=None, openapi_url=None)
# The cookie is signed, HttpOnly and SameSite=Lax. Set COOKIE_SECURE=1 where the site runs on https.
app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET, session_cookie="golden_hour",
                   max_age=12 * 60 * 60, same_site="lax", https_only=os.environ.get("COOKIE_SECURE") == "1")
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

app.include_router(events_router)


@app.middleware("http")
async def safety_headers(request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    if not request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-store"
    return response


# --- Who is signed in ----------------------------------------------------------------------

class NotSignedIn(Exception):
    pass


class NotAllowed(Exception):
    """Signed in, but waiting for approval, or suspended."""

    def __init__(self, viewer):
        self.viewer = viewer


def read_viewer(request: Request):
    """The signed-in user, read from the database on every request, or None."""
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    with connect() as db:
        return db.execute(
            "SELECT u.id, u.email, u.role, u.bank, u.approved, b.status AS bank_status,"
            "       EXISTS (SELECT 1 FROM runs WHERE run_key = 'SAMPLE') AS sample_loaded"
            "  FROM users u LEFT JOIN banks b ON b.bank = u.bank WHERE u.id = %s", [user_id]).fetchone()


def signed_in(request: Request):
    viewer = read_viewer(request)
    if viewer is None:
        raise NotSignedIn()
    if not page_data.may_see(viewer):
        raise NotAllowed(viewer)
    request.state.viewer = viewer
    return viewer


def admin_only(viewer: Annotated[dict, Depends(signed_in)]):
    if not page_data.is_admin(viewer):
        raise HTTPException(404)
    return viewer


def officer_only(viewer: Annotated[dict, Depends(signed_in)]):
    if page_data.is_admin(viewer):
        raise HTTPException(404)
    return viewer


Viewer = Annotated[dict, Depends(signed_in)]
Admin = Annotated[dict, Depends(admin_only)]
Officer = Annotated[dict, Depends(officer_only)]


def csrf_token(request):
    """A random value kept in the signed cookie and repeated in every form."""
    return request.session.setdefault("csrf", secrets.token_urlsafe(24))


def check_csrf(request: Request, csrf: Annotated[str, Form()] = ""):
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


def sureness(confidence):
    """The bars in docs/decision.md, section 2, in plain words."""
    if confidence is None:
        return "Not scored yet"
    if confidence >= 65:
        return "Strong signs of theft"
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


def page(request, name, status_code=200, **data):
    data["viewer"] = getattr(request.state, "viewer", None)
    data["csrf"] = csrf_token(request)
    return templates.TemplateResponse(request, name, data, status_code=status_code)


def go(path):
    return RedirectResponse(path, status_code=303)


@app.exception_handler(NotSignedIn)
def ask_to_sign_in(request, error):
    return go("/login")


@app.exception_handler(NotAllowed)
def show_waiting(request, error):
    suspended = error.viewer["bank_status"] == "SUSPENDED"
    return page(request, "waiting.html", 403, user=error.viewer, suspended=suspended)


@app.exception_handler(AnyHTTPException)
async def show_error(request, error):
    if request.url.path in MACHINE_PATHS:
        return await http_exception_handler(request, error)
    title, text = {
        403: ("This was not allowed", error.detail),
        404: ("We could not find that page", "It does not exist, or it is not one of your bank's cases."),
    }.get(error.status_code, ("That did not work", "Go back and try again."))
    return page(request, "error.html", error.status_code, title=title, text=text)


@app.exception_handler(psycopg.OperationalError)
def show_database_down(request, error):
    if request.url.path in MACHINE_PATHS:
        return JSONResponse({"ok": False, "database": False}, status_code=503)
    return page(request, "error.html", 503, title="We cannot reach the records right now",
                text="Nothing is lost. Wait a few seconds and reload this page.")


# --- Sign-in and sign-up -------------------------------------------------------------------

@app.get("/")
def home(viewer: Viewer):
    return go("/admin" if page_data.is_admin(viewer) else "/cases")


@app.get("/login")
def login_form(request: Request):
    return page(request, "login.html", errors={}, email="")


@app.post("/login", dependencies=CSRF)
def login(request: Request, email: Annotated[str, Form()] = "", password: Annotated[str, Form()] = ""):
    email = email.strip().lower()
    with connect() as db:
        user = db.execute("SELECT id, password_hash FROM users WHERE email = %s", [email]).fetchone()
    if not check_password(password, user["password_hash"] if user else NO_USER_HASH) or not user:
        return page(request, "login.html", 422, email=email,
                    errors={"password": "The email or the password is wrong."})
    request.session.clear()
    request.session["user_id"] = user["id"]
    return go("/")


@app.post("/logout", dependencies=CSRF)
def logout(request: Request):
    request.session.clear()
    return go("/login")


def bank_codes():
    with connect() as db:
        return [row["bank"] for row in db.execute("SELECT bank FROM banks ORDER BY bank").fetchall()]


@app.get("/signup")
def signup_form(request: Request):
    return page(request, "signup.html", errors={}, email="", bank="", banks=bank_codes())


@app.post("/signup", dependencies=CSRF)
def signup(request: Request, email: Annotated[str, Form()] = "", password: Annotated[str, Form()] = "",
           bank: Annotated[str, Form()] = ""):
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
            user = db.execute(
                "INSERT INTO users (email, password_hash, role, bank) VALUES (%s, %s, 'OFFICER', %s)"
                " ON CONFLICT (email) DO NOTHING RETURNING id", [email, hash_password(password), bank]).fetchone()
            if user:
                # Only a bank that never asked becomes PENDING. A suspended bank stays suspended.
                db.execute("UPDATE banks SET status = 'PENDING' WHERE bank = %s AND status = 'NONE'", [bank])
            else:
                errors["email"] = "This email already has an account. Sign in instead."
    if errors or not user:
        return page(request, "signup.html", 422, errors=errors, email=email, bank=bank, banks=banks)
    request.session.clear()
    request.session["user_id"] = user["id"]
    return go("/cases")


# --- Admin ---------------------------------------------------------------------------------

@app.get("/admin")
def admin(request: Request, viewer: Admin):
    overview = page_data.admin_overview()
    for bank in overview["banks"]:
        bank["waiting"] = [u["email"] for u in overview["users"]
                           if u["bank"] == bank["bank"] and not u["approved"]]
    return page(request, "admin.html", cases=page_data.list_cases(viewer), **overview)


@app.post("/admin/banks/{bank}/approve", dependencies=CSRF)
def approve_bank(bank: str, viewer: Admin):
    """Approving a new bank also approves the officer who asked first. Later officers wait."""
    with connect() as db:
        before = db.execute("SELECT status FROM banks WHERE bank = %s FOR UPDATE", [bank]).fetchone()
        if before is None:
            raise HTTPException(404)
        db.execute("UPDATE banks SET status = 'APPROVED' WHERE bank = %s", [bank])
        if before["status"] == "PENDING":
            db.execute("UPDATE users SET approved = true WHERE id ="
                       " (SELECT min(id) FROM users WHERE bank = %s AND role = 'OFFICER')", [bank])
    return go("/admin")


@app.post("/admin/banks/{bank}/suspend", dependencies=CSRF)
def suspend_bank(bank: str, viewer: Admin):
    with connect() as db:
        if db.execute("UPDATE banks SET status = 'SUSPENDED' WHERE bank = %s", [bank]).rowcount == 0:
            raise HTTPException(404)
    return go("/admin")


@app.post("/admin/users/{user_id}/approve", dependencies=CSRF)
def approve_user(user_id: int, viewer: Admin):
    with connect() as db:
        if db.execute("UPDATE users SET approved = true WHERE id = %s AND role = 'OFFICER'",
                      [user_id]).rowcount == 0:
            raise HTTPException(404)
    return go("/admin")


# --- Cases, messages and documents ---------------------------------------------------------

@app.get("/cases")
def cases(request: Request, viewer: Viewer):
    return page(request, "cases.html", cases=page_data.list_cases(viewer))


@app.get("/cases/{run_key}/{case_id}")
def case(request: Request, viewer: Viewer, run_key: str, case_id: str):
    found = page_data.get_case(viewer, run_key, case_id)
    if found is None:
        raise HTTPException(404)
    return page(request, "case.html", case=found)


@app.get("/messages")
def messages(request: Request, viewer: Viewer):
    return page(request, "messages.html", messages=page_data.list_messages(viewer))


@app.get("/documents")
def documents(request: Request, viewer: Viewer, read: str = ""):
    """The list, or the text of one document with ?read=ID."""
    document = page_data.get_document(viewer, read) if read else None
    if read and document is None:
        raise HTTPException(404)
    return page(request, "documents.html", document=document,
                documents=[] if document else page_data.list_documents(viewer))


# --- Notices. Every query names the officer's own bank. ------------------------------------

def notice_errors(title, body):
    errors = {}
    if not 1 <= len(title) <= 200:
        errors["title"] = "Write a title of 1 to 200 characters."
    if not 1 <= len(body) <= 5000:
        errors["body"] = "Write the notice in 1 to 5,000 characters."
    return errors


def notices_page(request, viewer, status_code=200, **form):
    shown = {"edit_id": None, "title": "", "body": "", "errors": {}, **form}
    return page(request, "notices.html", status_code, notices=page_data.list_notices(viewer), form=shown)


@app.get("/notices")
def notices(request: Request, viewer: Officer):
    return notices_page(request, viewer)


@app.post("/notices", dependencies=CSRF)
def add_notice(request: Request, viewer: Officer, title: Annotated[str, Form()] = "",
               body: Annotated[str, Form()] = ""):
    title, body = title.strip(), body.strip()
    errors = notice_errors(title, body)
    if errors:
        return notices_page(request, viewer, 422, title=title, body=body, errors=errors)
    with connect() as db:
        db.execute("INSERT INTO notices (bank, title, body) VALUES (%s, %s, %s)", [viewer["bank"], title, body])
    return go("/notices")


@app.post("/notices/{notice_id}", dependencies=CSRF)
def change_notice(request: Request, viewer: Officer, notice_id: int, title: Annotated[str, Form()] = "",
                  body: Annotated[str, Form()] = ""):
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
def delete_notice(viewer: Officer, notice_id: int):
    with connect() as db:
        if db.execute("DELETE FROM notices WHERE id = %s AND bank = %s",
                      [notice_id, viewer["bank"]]).rowcount == 0:
            raise HTTPException(404)
    return go("/notices")
