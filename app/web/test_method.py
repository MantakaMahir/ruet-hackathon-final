"""The page "How we decide" must show the points the code really uses."""
from app.fraud import score
from app.web import method
from app.web.test_privacy import records, sign_in  # noqa: F401


def test_every_source_number_exists() -> None:
    used = {row[3] for row in method.ACCOUNT} | {row[2] for row in method.DESIGN}
    assert used - {None} == set(method.SOURCES)


def test_every_point_in_the_code_is_on_the_page() -> None:
    first, last = "CLAIM_MATCHES", "SMALL_SHARE"
    names = list(vars(score))
    in_code = [vars(score)[name] for name in names[names.index(first):names.index(last) + 1]]
    assert sorted(in_code) == sorted(row[0] for row in method.THEFT + method.ACCOUNT)


def test_the_page_says_that_the_second_ai_can_move_the_points() -> None:
    page = sign_in("A").get("/method").text
    assert f"by {score.REVIEW_LIMIT} points at most" in page and "always decides the same" not in page
