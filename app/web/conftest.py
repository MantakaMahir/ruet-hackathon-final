import pytest

from app.web import site


@pytest.fixture(autouse=True)
def jinja_pages(monkeypatch):
    """The older tests read the Jinja pages, also where the new front end was built. test_site.py brings its own pages."""
    monkeypatch.setattr(site, "pages", {})
