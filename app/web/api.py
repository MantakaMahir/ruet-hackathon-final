"""The JSON routes of the new front end, all under /api/.

Each one calls the same function as the page with the same name in main.py, so the sign-in, approval, CSRF and bank
checks are the same. Every answer then names its fields one by one: a field that no screen shows never leaves the server.
"""
from collections.abc import Callable, Coroutine
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as AnyHTTPException

from app.types import Row
from app.web import corrections, main, page_data
from app.web.main import CSRF, Admin, Officer, Viewer

NOT_FOUND = "We could not find that page", "It does not exist, or it is not one of your bank's cases."


def problem(status: int, code: str, title: str, text: str) -> JSONResponse:
    return JSONResponse({"error": code, "title": title, "text": text}, status_code=status)


class JsonRoute(APIRoute):
    """Every error as JSON. The pages turn the same errors into a redirect or a page."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def answer(request: Request) -> Response:
            try:
                return await handler(request)
            except main.NotSignedIn:
                return problem(401, "signed_out", "You are signed out", "Sign in again to go on.")
            except main.NotAllowed as error:
                suspended = error.viewer["bank_status"] == "SUSPENDED"
                return problem(403, "suspended" if suspended else "waiting", "No access", "The admin has to approve this first.")
            except AnyHTTPException as error:
                title, text = {
                    403: ("This was not allowed", error.detail),
                    404: NOT_FOUND,
                    413: ("That is too much text", "Make it shorter and try again."),
                }.get(error.status_code, ("That did not work", "Try again."))
                return problem(error.status_code, "failed", title, text)
            except psycopg.DataError:
                return problem(422, "failed", "That did not work", "The form or the address has text we cannot use.")
            except psycopg.OperationalError:
                return problem(503, "no_database", "We cannot reach the records right now", "Nothing is lost. Wait a few seconds.")
        return answer


# response_model=None on the routes below: FastAPI sends our answer as it is, and does not rebuild it from the type.
router = APIRouter(prefix="/api", route_class=JsonRoute)


def pick(row: Row, *fields: str) -> Row:
    return {field: row[field] for field in fields}


def as_json(answer: Any) -> JSONResponse:
    """What a page route of main.py did, as JSON. It redirects when it worked, and shows its form again when not."""
    if answer.status_code == 303:
        result = JSONResponse({"ok": True})
    else:
        errors = answer.context.get("errors") or answer.context.get("form", {}).get("errors")
        result = JSONResponse({"error": "form", "errors": errors}, status_code=answer.status_code)
    result.raw_headers.extend(header for header in answer.raw_headers if header[0] == b"set-cookie")
    return result


# --- Sign-in -------------------------------------------------------------------------------

@router.get("/session", response_model=None)
def session(request: Request) -> Row:
    """Who is signed in, and the token for the forms. Never an error when nobody is."""
    viewer = main.read_viewer(request)
    found = {"state": "signed_out", "viewer": None, "csrf": main.csrf_token(request)}
    if viewer:
        allowed = page_data.may_see(viewer)
        found["state"] = "ok" if allowed else "suspended" if viewer["bank_status"] == "SUSPENDED" else "waiting"
        found["viewer"] = pick(viewer, "email", "bank") | {"admin": page_data.is_admin(viewer),
                                                           "sample_loaded": allowed and viewer["sample_loaded"]}
    return found


@router.get("/banks", response_model=None)
def banks() -> list[str]:
    return main.bank_codes()


@router.post("/login", dependencies=CSRF)
def login(request: Request, email: Annotated[str, Form()] = "", password: Annotated[str, Form()] = "") -> JSONResponse:
    return as_json(main.login(request, email, password))


@router.post("/logout", dependencies=CSRF)
def logout(request: Request) -> JSONResponse:
    return as_json(main.logout(request))


@router.post("/signup", dependencies=CSRF)
def signup(request: Request, email: Annotated[str, Form()] = "", password: Annotated[str, Form()] = "",
           bank: Annotated[str, Form()] = "") -> JSONResponse:
    return as_json(main.signup(request, email, password, bank))


# --- Admin ---------------------------------------------------------------------------------

@router.get("/admin", response_model=None)
def admin(viewer: Admin) -> Row:
    overview = page_data.admin_overview()
    return {
        "banks": [pick(bank, "bank", "status", "open_cases") for bank in overview["banks"]],
        "users": [pick(user, "id", "email", "bank", "approved") for user in overview["users"]],
        "activity": [pick(step, "at", "bank", "case_id", "title", "ok") for step in overview["activity"]],
        "failures": [pick(failure, "at", "bank", "case_id", "what", "next") for failure in overview["failures"]],
        **pick(overview, "llm_cost_usd_total", "llm_calls_without_price"),
        "llm_cost_without_case": [pick(row, "what", "usd") for row in overview["llm_cost_without_case"]],
        "cases": [pick(case, "run_key", "run_id", "case_id", "llm_cost_usd") | outcome(case)
                  for case in page_data.list_cases(viewer)],
    }


@router.post("/admin/banks/{bank}/approve", dependencies=CSRF)
def approve_bank(bank: str, viewer: Admin) -> JSONResponse:
    return as_json(main.approve_bank(bank, viewer))


@router.post("/admin/banks/{bank}/suspend", dependencies=CSRF)
def suspend_bank(bank: str, viewer: Admin) -> JSONResponse:
    return as_json(main.suspend_bank(bank, viewer))


@router.post("/admin/users/{user_id}/approve", dependencies=CSRF)
def approve_user(user_id: int, viewer: Admin) -> JSONResponse:
    return as_json(main.approve_user(user_id, viewer))


# --- Cases ---------------------------------------------------------------------------------

def outcome(case: Row) -> Row:
    """The code, for the colour, with its short and its long words."""
    code = case["outcome"]
    return {"outcome": code, "outcome_word": page_data.words(code) if code else None,
            "outcome_text": main.OUTCOMES.get(code, page_data.words(code)) if code else None}


def summary(case: Row) -> Row:
    return outcome(case) | pick(case, "run_key", "run_id", "case_id", "opened_at", "run_over", "victim_bank", "only_reported",
                                "stolen_amount", "frozen_amount", "urgent", "unsure", "unsure_reason", "llm_cost_usd")


@router.get("/cases", response_model=None)
def cases(viewer: Viewer) -> list[Row]:
    return [summary(case) | pick(case, "linked") for case in page_data.list_cases(viewer)]


def map_box(box: Row, first: bool) -> Row:
    """One account of the money map: what its box says, and not the numbers behind it."""
    if box["cash"]:
        state, amount = "CASH", box["got"]
    elif box["again"] is not None:
        state, amount = "AGAIN", None
    elif box["frozen"]:
        state, amount = "FROZEN", box["frozen"]
    elif first:
        state, amount = "SENT", box["out"]
    else:
        state, amount = "PASSED_ON" if box["out"] else "NOT_FROZEN", None
    return pick(box, "bank", "account") | {"state": state, "amount": amount,
                                           "again": box["again"] if state == "AGAIN" else None}


def map_arrows(drawn: Row) -> list[Row]:
    """Each arrow with the [column, row] of the boxes it joins. main's map gives only the points it starts and ends at."""
    boxes = [(column, row, box) for column, boxes in enumerate(drawn["columns"]) for row, box in enumerate(boxes)]
    return [pick(arrow, "amount", "payments", "cash", "text") | {
        "from": next([c, r] for c, r, box in boxes
                     if box["x"] + drawn["box"] == arrow["x1"] and box["y"] <= arrow["y1"] <= box["y"] + box["height"]),
        "to": next([c, r] for c, r, box in boxes
                   if box["x"] == arrow["x2"] and box["y"] <= arrow["y2"] <= box["y"] + box["height"]),
    } for arrow in drawn["arrows"]]


def correction_shown(decision: Row) -> Row:
    made = decision["correction"]
    return {"account_id": decision["account_id"],
            "correction": pick(made, "id", "who", "email", "at", "says", "why") if made else None}


def correction_used(used: Row) -> Row:
    """An earlier correction that a step read. Its case is named only to somebody who may open it, its writer's email never."""
    return pick(used, "followed", "who", "at", "says", "why", "taken_back") | {
        "case": pick(used, "run_key", "case_id", "run_id") if used["may_open"] else None}


@router.get("/cases/{run_key}/{case_id}", response_model=None)
def case(viewer: Viewer, run_key: str, case_id: str) -> Row:
    found = page_data.get_case(viewer, run_key, case_id)
    if found is None:
        raise HTTPException(404)
    made = corrections.for_case(viewer, run_key, case_id)
    drawn = found["money_map"]
    return summary(found) | {
        "on_path": found["your_role"] == "ON_PATH",
        "sureness": main.sureness(found["confidence"]),
        "doubts": made["doubts"],  # of the corrections. The other doubts stand in the steps
        **pick(found, "hidden_note", "confidence", "message_to_caller", "report_to_bank", "hidden_link"),
        "messages": [pick(message, "at", "text", "reply") | {
            "files": [pick(file, "name", "what_it_says", "matches_records") for file in message["files"]],
            "questions": [{"question": asked["question"], "answer": asked["answer"],
                           "note": None if asked["answer"] else asked["note"]} for asked in message["questions"]],
        } for message in found["messages"]],
        "steps": [pick(step, "id", "at", "title", "reason", "document_id", "evidence", "confidence", "unsure_about", "result", "ok") | {
            "points": [pick(point, "points", "why") for point in step["points"]],
            "used": correction_used(made["used"][step["id"]]) if step["id"] in made["used"] else None,
            "decision": correction_shown(made["open"][step["id"]]) if step["id"] in made["open"] else None,
        } for step in found["steps"]],
        "hops": [pick(hop, "at", "from", "from_bank", "to", "to_bank", "amount", "stolen_amount") for hop in found["hops"]],
        "freezes": [pick(freeze, "bank", "account", "amount", "expires_at") | {
            "kind": page_data.words(freeze["kind"]), "status": page_data.words(freeze["status"])} for freeze in found["freezes"]],
        "money_map": drawn and {
            "headings": drawn["headings"], "arrows": map_arrows(drawn),
            "columns": [[map_box(box, first=number == 0) for box in column] for number, column in enumerate(drawn["columns"])]},
        "linked_cases": [pick(other, "case_id", "victim_bank", "amount", "account", "bank") for other in found["linked_cases"]],
    }


@router.post("/cases/{run_key}/{case_id}/corrections", dependencies=CSRF)
def correct(request: Request, viewer: Viewer, run_key: str, case_id: str, account_id: Annotated[str, Form()] = "",
            verdict: Annotated[str, Form()] = "", why: Annotated[str, Form()] = "") -> JSONResponse:
    return as_json(main.correct(request, viewer, run_key, case_id, account_id, verdict, why))


@router.post("/cases/{run_key}/{case_id}/corrections/{correction_id}/take-back", dependencies=CSRF)
def take_back(viewer: Viewer, run_key: str, case_id: str, correction_id: int) -> JSONResponse:
    return as_json(main.take_back_correction(viewer, run_key, case_id, correction_id))


# --- Messages, documents, method -----------------------------------------------------------

@router.get("/messages", response_model=None)
def messages(viewer: Viewer) -> list[Row]:
    return [pick(message, "at", "bank", "text", "reply", "final", "reason", "sources", "run_key", "case_id", "llm_cost_usd") | {
        "reply_status": page_data.words(message["reply_status"]) or None} for message in page_data.list_messages(viewer)]


DOCUMENT = "document_id", "issuer", "title", "effective", "in_force"


@router.get("/documents", response_model=None)
def documents(viewer: Viewer) -> list[Row]:
    return [pick(document, *DOCUMENT) for document in page_data.list_documents(viewer)]


@router.get("/documents/{document_id}", response_model=None)
def document(viewer: Viewer, document_id: str) -> Row:
    found = page_data.get_document(viewer, document_id)
    if found is None:
        raise HTTPException(404)
    return pick(found, *DOCUMENT, "text")


@router.get("/method", response_model=None)
def how_we_decide(request: Request, viewer: Viewer) -> Row:
    page: Any = main.how_we_decide(request, viewer)
    shown = page.context
    return {field: shown[field] for field in ("bars", "theft", "account", "design", "tried", "sources")}


# --- Notices -------------------------------------------------------------------------------

@router.get("/notices", response_model=None)
def notices(viewer: Officer) -> list[Row]:
    return [pick(notice, "id", "title", "body", "updated_at") for notice in page_data.list_notices(viewer)]


@router.post("/notices", dependencies=CSRF)
def add_notice(request: Request, viewer: Officer, title: Annotated[str, Form()] = "",
               body: Annotated[str, Form()] = "") -> JSONResponse:
    return as_json(main.add_notice(request, viewer, title, body))


@router.post("/notices/{notice_id}", dependencies=CSRF)
def change_notice(request: Request, viewer: Officer, notice_id: int, title: Annotated[str, Form()] = "",
                  body: Annotated[str, Form()] = "") -> JSONResponse:
    return as_json(main.change_notice(request, viewer, notice_id, title, body))


@router.post("/notices/{notice_id}/delete", dependencies=CSRF)
def delete_notice(viewer: Officer, notice_id: int) -> JSONResponse:
    return as_json(main.delete_notice(viewer, notice_id))
