"""No phone number may reach a log, not even inside an error report that quotes a customer's message."""
import logging
import re

# 01711111111, 01711-111111, +880 1711 111111, 00880..., the city's own 01XXX-110234, and Bangla digits (\d matches those too).
# A word may touch it, as in "phone01711111111". An id such as TX-0171111111 or a date such as 2027-01-01 is no phone.
PHONE = re.compile(r"(?<!\d)(?<![A-Z\d]-)\+?(?:[0০]{0,2}[8৮]{2}[ -]?)?[0০][ -]?[1১](?:[ -]?[\dXx]){8,9}(?!\d)")


def mask(text: str) -> str:
    return PHONE.sub("[phone hidden]", text)


class Masked(logging.Formatter):
    def __init__(self, inner: logging.Formatter) -> None:
        super().__init__()
        self.inner = inner

    def format(self, record: logging.LogRecord) -> str:
        return mask(self.inner.format(record))  # the finished line, with the error report


def start_logs(level: int) -> None:
    """Call once when a program starts. uvicorn sets up its own loggers before it loads our app."""
    logging.basicConfig(level=level, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    for name in ("", "uvicorn", "uvicorn.access"):
        for handler in logging.getLogger(name).handlers:
            handler.setFormatter(Masked(handler.formatter or logging.Formatter()))
