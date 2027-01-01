"""Serves the new front end, if it was built into app/web/site/ (see frontend/). Without that folder, or with OLD_PAGES=1,
the Jinja pages are served.

Every page route of main.py runs as before, with all its checks. Only the last step differs: page() sends the built
HTML file, which holds no data, and the browser then asks app/web/api.py for the data.
"""
import base64
import hashlib
import html
import os
import re
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.db.connection import load_env
from app.types import Row

FOLDER = Path(__file__).parent / "site"
INLINE = re.compile(r"<script(?![^>]*\ssrc=)[^>]*>(.*?)</script>", re.S)
NAMES = {"case": "cases"}  # one built page shows the list and one case: it reads the ids from the address
POLICY = "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"

load_env()
router = APIRouter()


class BuiltPage(HTMLResponse):
    """Like the answer of a template: app/web/api.py reads what the page would have shown."""
    context: Row


def policy(text: str) -> str:
    """The same strict policy as for the old pages, plus the hash of each inline script that Next.js wrote into this file."""
    hashes = {base64.b64encode(hashlib.sha256(script.encode()).digest()).decode() for script in INLINE.findall(text)}
    return f"{POLICY}; script-src 'self' " + " ".join(f"'sha256-{found}'" for found in sorted(hashes))


def read_pages(folder: Path) -> dict[str, tuple[str, str]]:
    """{page name: (html, its policy)}. Read once, at the start."""
    texts = {file.stem: file.read_bytes().decode() for file in folder.glob("*.html")}
    return {name: (text, policy(text)) for name, text in texts.items()}


pages = {} if os.environ.get("OLD_PAGES") else read_pages(FOLDER)
# What the router of Next.js loads when a visitor clicks a link. They hold no data either.
payloads = {file.relative_to(FOLDER).as_posix(): file for file in FOLDER.rglob("*.txt")}


def page(request: Request, template: str, status_code: int, data: Row) -> HTMLResponse | None:
    """The built page instead of this template, or None if there is none."""
    name = template.removesuffix(".html")
    text, its_policy = pages.get(NAMES.get(name, name), (None, None))
    if text is None or its_policy is None:
        return None
    if name == "error":  # the words are only known here
        words = "".join(f'<meta name="error-{part}" content="{html.escape(str(data[part]))}">' for part in ("title", "text"))
        text = text.replace("</head>", words + "</head>", 1)
    if request.headers.get("sec-fetch-dest") == "empty":
        # A script asks for this page: static/live.js, in a tab from before the new front end. Another title makes it load anew.
        text = text.replace("<title>", "<title>New version: ", 1)
    response = BuiltPage(text, status_code, headers={"Content-Security-Policy": its_policy})
    response.context = data
    return response


@router.get("/{name:path}.txt", include_in_schema=False)
def payload(name: str) -> FileResponse:
    if f"{name}.txt" not in payloads:
        raise HTTPException(404)
    return FileResponse(payloads[f"{name}.txt"])


def add_files(app: FastAPI) -> None:
    if (FOLDER / "_next").is_dir():
        # Only these public files are compressed, never an answer that holds a form token.
        app.mount("/_next", GZipMiddleware(StaticFiles(directory=FOLDER / "_next")), name="built")
