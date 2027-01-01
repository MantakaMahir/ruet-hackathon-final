"""Tests for the identity check of a release request. No network, no database rows."""
from datetime import datetime, timedelta

import pytest

from app.worker import release

NOW = datetime.fromisoformat("2027-01-01T23:20:00+06:00")
ROWS = [{"at": NOW - timedelta(days=2), "amount": 4300}, {"at": NOW - timedelta(days=90), "amount": 9999}]
CODE = {"result": {"code": "482913", "phone": "hidden"}}


def check(monkeypatch, code_text, activity_text, sim_changed=None):
    monkeypatch.setattr(release, "city_now", lambda run: NOW)
    monkeypatch.setattr(release, "answer", lambda run_key, asked: {"text": asked["text"]})
    run = type("Run", (), {"key": "k", "row": lambda self: None})()
    asked = [{"body": {"info": "ONE_TIME_CODE"}, "text": code_text},
             {"body": {"info": "RECENT_ACTIVITY"}, "text": activity_text}]
    return release.check_identity(run, {"sim_changed": sim_changed}, ROWS, CODE, asked)[0]


@pytest.mark.parametrize("code_text, activity_text, ok", [
    ("code holo 482913", "I paid 4,300 taka two days ago", True),
    ("৪৮২৯১৩", "৪৩০০ টাকা দিয়েছি", True),           # Bangla digits count
    ("482914", "I paid 4,300 taka two days ago", False),
    (None, "I paid 4,300 taka two days ago", False),
    ("482913", None, False),
    ("482913", "I paid 5,000 taka", False),          # not in the records
    ("482913", "I paid 9,999 taka", False),          # too long ago to be recent
])
def test_code_and_activity_are_both_needed(monkeypatch, code_text, activity_text, ok):
    assert check(monkeypatch, code_text, activity_text) is ok


def test_a_code_proves_nothing_after_a_sim_change(monkeypatch):
    new_sim = (NOW - timedelta(hours=10)).isoformat()
    assert not check(monkeypatch, "482913", "4,300 taka", sim_changed=new_sim)
    old_sim = (NOW - timedelta(hours=100)).isoformat()
    assert check(monkeypatch, "482913", "4,300 taka", sim_changed=old_sim)
