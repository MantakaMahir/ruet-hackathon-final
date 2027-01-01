import io
import logging

import pytest

from app.private_logs import Masked, mask


@pytest.mark.parametrize("phone", ["01711111111", "01711-111111", "+8801711111111", "+880 1711 111111", "8801711111111", "008801711111111",
                                   "01000-009011", "01XXX-110234",
                                   "০১৭১১১১১১১১", "+৮৮০১৭১১১১১১১১"])
def test_a_phone_number_is_hidden(phone: str) -> None:
    assert mask(f"call {phone} now") == "call [phone hidden] now"


def test_a_phone_number_that_touches_a_word_is_hidden() -> None:
    assert mask("phone01711111111, নম্বর০১৭১১১১১১১১, mobile-01711 111111") == (
        "phone[phone hidden], নম্বর[phone hidden], mobile-[phone hidden]")


def test_ids_times_and_amounts_stay_readable() -> None:
    line = "2027-01-01 10:11:31,863 worker INFO case=K-1 TX-0171111111 account=NB-4471 amount=130000 ms=6703"
    assert mask(line) == line


def test_an_error_report_with_a_customers_words_is_masked_too() -> None:
    out = io.StringIO()
    handler = logging.StreamHandler(out)
    handler.setFormatter(Masked(logging.Formatter("%(message)s")))
    log = logging.Logger("test")
    log.addHandler(handler)
    try:
        raise ValueError("bad row: 'amar number 01711111111, taka chole gese'")
    except ValueError:
        log.exception("job failed")
    assert "0171" not in out.getvalue() and "[phone hidden]" in out.getvalue() and "Traceback" in out.getvalue()
