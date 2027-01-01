"""The page "How we decide" must show the points the code really uses."""
from app.fraud import score
from app.web import method


def test_every_source_number_exists():
    used = {row[3] for row in method.ACCOUNT} | {row[2] for row in method.DESIGN}
    assert used - {None} == set(method.SOURCES)


def test_every_point_in_the_code_is_on_the_page():
    first, last = "CLAIM_MATCHES", "SMALL_SHARE"
    names = list(vars(score))
    in_code = [vars(score)[name] for name in names[names.index(first):names.index(last) + 1]]
    assert sorted(in_code) == sorted(row[0] for row in method.THEFT + method.ACCOUNT)
