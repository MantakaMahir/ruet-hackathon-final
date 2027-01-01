"""The built front end behind the same checks as the Jinja pages. Uses a tiny built site, so no build is needed."""
import base64
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db.connection import connect
from app.types import Row
from app.web import site
from app.web.main import app
from app.web.test_privacy import RUN, records, sign_in  # noqa: F401

SCRIPT = 'self.__next_f.push([1,"line one\\n"])\nconsole.log("<b>")'


@pytest.fixture(autouse=True)
def built(jinja_pages: None, records: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Row:  # noqa: F811
    clients = {bank: sign_in(bank) for bank in "AD"}  # with the old form, which has the token in it
    for name in ("login", "cases", "waiting", "error", "admin", "documents"):
        (tmp_path / f"{name}.html").write_bytes(
            f'<html><head><title>{name}</title></head><script src="/_next/a.js" async=""></script><script id="_R_">{SCRIPT}</script></html>'.encode())
    monkeypatch.setattr(site, "pages", site.read_pages(tmp_path))
    return clients


def test_the_page_comes_with_the_hash_of_its_own_scripts_and_nothing_looser(built: Row) -> None:
    answer = built["A"].get("/cases")
    policy = answer.headers["content-security-policy"]
    assert answer.status_code == 200 and "<title>cases" in answer.text
    assert "unsafe" not in policy and policy.startswith("default-src 'self'; frame-ancestors 'none'")
    assert policy.endswith("script-src 'self' 'sha256-" + base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode() + "'")
    assert answer.headers["cache-control"] == "no-store"


def test_the_checks_of_the_old_pages_still_run(built: Row) -> None:
    assert TestClient(app).get("/cases", follow_redirects=False).headers["location"] == "/login"
    assert "<title>cases" in built["A"].get(f"/cases/{RUN}/K-1").text
    foreign, admin = built["D"].get(f"/cases/{RUN}/K-1"), built["A"].get("/admin")
    assert foreign.status_code == admin.status_code == 404
    assert "<title>error" in foreign.text and "TEST-A" not in foreign.text
    assert '<meta name="error-title" content="We could not find that page">' in foreign.text
    with connect() as db:
        db.execute("UPDATE banks SET status = 'SUSPENDED' WHERE bank = 'TEST-A'")
    waiting = built["A"].get("/cases")
    assert waiting.status_code == 403 and "<title>waiting" in waiting.text


def test_only_files_of_the_build_are_served(built: Row, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "cases.txt").write_text("payload")
    monkeypatch.setattr(site, "payloads", {"cases.txt": tmp_path / "cases.txt"})
    assert built["A"].get("/cases.txt").text == "payload"
    for path in ("/requirements.txt", "/../requirements.txt", "/%2e%2e/requirements.txt", "/cases/..%2f..%2f.env.txt"):
        assert built["A"].get(path).status_code == 404


def test_health_still_answers_json(built: Row) -> None:
    assert set(built["A"].get("/health").json()) == {"ok", "database", "worker_seen_seconds_ago"}


def test_a_tab_from_before_the_new_pages_loads_itself_anew(built: Row) -> None:
    """static/live.js reloads its tab when the title is another one. The browser marks the requests of a script."""
    assert "<title>New version: cases" in built["A"].get("/cases", headers={"Sec-Fetch-Dest": "empty"}).text
    assert "<title>cases" in built["A"].get("/cases", headers={"Sec-Fetch-Dest": "document"}).text


def test_one_setting_leads_back_to_the_old_pages() -> None:
    (site.FOLDER / "login.html").is_file() or pytest.skip("the front end is not built")
    count = "from app.web import site; print(len(site.pages))"
    counts = [subprocess.run([sys.executable, "-c", count], env={**os.environ, "OLD_PAGES": value}, capture_output=True, text=True, check=True).stdout.strip()
              for value in ("", "1")]
    assert counts[0] != "0" and counts[1] == "0"
