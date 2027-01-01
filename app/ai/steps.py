"""The six AI steps, one function each. The worker calls these and nothing else in this folder
(apart from the plain checks in checks.py).

Every step works the same way:
1. Send the input as JSON, so a customer's text stays marked as data.
2. Call the model through client.py.
3. Run the checks in checks.py.
4. If the AI failed or a check failed, use the code-only answer and list the problems.

No step raises because of the AI, and no step can act on an account.
Call them from one running event loop (the worker), because they share one limit of 6 calls.
"""
from dataclasses import dataclass, field

import pymupdf
from pydantic import BaseModel

from app.ai import checks, client
from app.ai.shapes import Answer, DocumentRules, FileRead, MessageRead, Review, Texts
from app.types import Row

MAX_FILE_PAGES = 5  # customer files are short, and each page takes seconds
MAX_TEXT_PAGES = 50              # the longest document in the library has under 10
MAX_PAGE_PIXELS = 4_000_000      # of the picture we make. A4 at 150 dpi has 2.2 million
MAX_SCAN_PIXELS = 50_000_000     # of a picture inside the file. A4 scanned at 600 dpi has 35 million


@dataclass
class StepResult[T: BaseModel | None]:
    data: T                   # None only when there is no safe code-only answer
    usage: list[Row]         # one row for llm_calls per call. Usually one, two after a retry
    problems: list[str] = field(default_factory=list)  # anything here means: mark the case unsure
    used_fallback: bool = False                        # True if code wrote (part of) the answer


def pdf_text(pdf: bytes) -> str:
    """The text layer of a PDF. A scan or a broken file gives an empty string."""
    try:
        with pymupdf.open(stream=pdf, filetype="pdf") as document:
            pages = range(min(document.page_count, MAX_TEXT_PAGES))
            return "\n".join(str(document[i].get_text()) for i in pages).strip()
    except Exception:  # the PDF library has many kinds of errors, and a customer's file must never stop a case
        return ""


def pdf_images(pdf: bytes, max_pages: int) -> tuple[list[bytes], int]:
    """(the first pages as PNG pictures, how many pages there are). A broken or huge file gives ([], 0)."""
    try:
        with pymupdf.open(stream=pdf, filetype="pdf") as document:
            count = document.page_count
            return [page_picture(document[i]) for i in range(min(count, max_pages))], count
    except Exception:  # see pdf_text()
        return [], 0


def page_picture(page: pymupdf.Page) -> bytes:
    """One page as PNG at 150 dpi, or less for a very large page. A file of a few kB can hold a picture that
    needs gigabytes of memory, so we look at its size before we open it."""
    if any(width * height > MAX_SCAN_PIXELS for _, _, width, height, *_ in page.get_images(full=True)):
        raise ValueError("A picture in the file is too large")
    zoom = min(150 / 72, (MAX_PAGE_PIXELS / (page.rect.width * page.rect.height)) ** 0.5)
    return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")


async def read_message(text: str, transfer_ref: str | None = None,
                       own_accounts: list[str] | None = None) -> StepResult[MessageRead]:
    """Customer message -> MessageRead."""
    fields = {"message_text": text, "transfer_ref": transfer_ref, "own_accounts": own_accounts or []}
    call = await client.call_model("read_message", fields, MessageRead, client.CHEAP_MODEL)
    if call.data is None:
        return StepResult(checks.read_by_pattern(text, transfer_ref), [call.usage], [checks.NO_AI], True)
    problems = checks.fix_message_read(call.data, text, transfer_ref)
    call.data.unsure_about += problems
    return StepResult(call.data, [call.usage], problems)


async def read_file(file_id: str, pdf: bytes) -> StepResult[FileRead]:
    """PDF from a customer, scans too -> FileRead.

    The file is only a claim. Use checks.file_problems before it counts as evidence.
    """
    images, page_count = pdf_images(pdf, MAX_FILE_PAGES)
    if not images:  # not a fallback: the AI cannot open it later either, so nobody has to try again
        return StepResult(_unread_file(pdf, "The file could not be opened"), [], ["The file could not be opened"])
    call = await client.call_model("read_file", {"file_id": file_id}, FileRead, client.CHEAP_MODEL, images=images)
    if call.data is None:
        problem = "The AI could not read this file"
        return StepResult(_unread_file(pdf, problem), [call.usage], [problem], True)
    problems: list[str] = []
    if page_count > MAX_FILE_PAGES:
        problems.append(f"Only the first {MAX_FILE_PAGES} of {page_count} pages were read")
    call.data.unsure_about += problems
    return StepResult(call.data, [call.usage], problems)


def _unread_file(pdf: bytes, problem: str) -> FileRead:
    """Without AI, use only ids from a text layer. We do not guess the kind or the amount."""
    text = pdf_text(pdf)
    return FileRead(
        file_kind="UNCLEAR", amount=None, date_text=None,
        transfer_ids=checks.find_transfer_ids(text), account_ids=checks.find_account_ids(text),
        names=[], readable=False, unsure_about=[problem],
    )


async def write_texts(
    language: str,
    facts_for_caller: Row,
    facts_for_bank: Row,
    caller_is_owner: bool,
    caller_text: str = "",
) -> StepResult[Texts]:
    """Facts from code -> Texts. After one retry, a text that still fails a check is replaced by a fixed one.

    Useful keys in facts_for_caller: outcome, doing_now, why, stolen_amount, frozen_amount, not_frozen_amount,
    missing, next_step. Code works out every amount: the AI may not add or subtract.
    Leave phone numbers and one-time codes out of both.
    """
    if not caller_is_owner:
        facts_for_caller = {}  # the model never sees facts it must not tell
    fields = {
        "language": language, "caller_is_owner": caller_is_owner, "caller_text": caller_text,
        "facts_for_caller": facts_for_caller, "facts_for_bank": facts_for_bank,
    }
    fixed = checks.fixed_texts(language, facts_for_caller, facts_for_bank, caller_is_owner, caller_text)
    usage: list[Row] = []
    texts: Texts | None = None
    caller_problems: list[str] = []
    report_problems: list[str] = []
    for _ in range(2):
        call = await client.call_model("write_texts", fields, Texts, client.CHEAP_MODEL)
        usage.append(call.usage)
        if call.data is None:
            break  # client.py already tried twice
        texts = call.data
        # A caller who is not the owner always gets the fixed reply, so nothing private can slip out.
        if not caller_is_owner:
            texts.message_to_caller = fixed.message_to_caller
        caller_problems = checks.reply_problems(texts.message_to_caller, language, facts_for_caller, caller_text)
        report_problems = checks.report_problems(texts.report_to_bank, facts_for_bank)
        if not caller_problems and not report_problems:
            return StepResult(texts, usage)
        fields["last_try_was_rejected_because"] = caller_problems + report_problems

    if texts is None:
        return StepResult(fixed, usage, ["The AI was not available, so fixed texts were used"], True)
    if caller_problems:
        texts.message_to_caller = fixed.message_to_caller
    if report_problems:
        texts.report_to_bank = fixed.report_to_bank
    return StepResult(texts, usage, caller_problems + report_problems, True)


async def answer_question(question: str, language: str, documents: list[Row]) -> StepResult[Answer]:
    """Question + documents in force -> Answer.

    Each document is {"document_id", "title", "issuer", "text"}. Code picks them: only the caller's
    bank and the city, plus that bank's notices. One that is not in force yet also has "starts_later". Leave out staff-only ones.
    """
    # The documents come first and in a fixed order, so the provider can reuse them between questions.
    fields = {
        "documents": sorted(documents, key=lambda d: d["document_id"]),
        "question": question, "language": language,
    }
    usage, problems = [], ["The AI was not available"]
    for _ in range(2):
        call = await client.call_model("answer_question", fields, Answer, client.CHEAP_MODEL)
        usage.append(call.usage)
        if call.data is None:
            break
        problems = checks.answer_problems(call.data, question, language, documents)
        if not problems:
            return StepResult(call.data, usage)
        fields["last_try_was_rejected_because"] = problems
    return StepResult(checks.no_answer(language, question, "; ".join(problems)), usage, problems, True)


async def review_case(facts: Row) -> StepResult[Review | None]:
    """Facts of an unclear case -> Review, or None. app/fraud/decide.py applies it.

    Only for a score of 30 to 64, and only if the answer could change what we do.
    """
    call = await client.call_model("review_case", {"facts": facts}, Review, client.STRONG_MODEL, max_tokens=6000)
    if call.data is None:
        return StepResult(None, [call.usage], ["The review was not available, so the score from code stands"], True)
    problems = checks.review_problems(call.data, facts)
    if problems:
        return StepResult(None, [call.usage], problems, True)
    return StepResult(call.data, [call.usage])


async def read_document(document: Row, known_document_ids: list[str],
                        pdf: bytes | None = None) -> StepResult[DocumentRules | None]:
    """One bank document -> DocumentRules. A rule that fails a check stays in the list, but allows nothing: so we know
    that the document has its own rule for this action, and the old one must not go on in its place.

    `document` is the city's own object (id, issuer, title, effective, replaces, body). Give `pdf` when body is null.
    This may take 60 seconds per try, not 20: documents are long, and it normally runs before a run starts.
    """
    source_text = document.get("body") or (pdf_text(pdf) if pdf else "")
    images: list[bytes] = []
    if pdf and not source_text:  # a scan: send pictures. Without text we cannot check the rule, so it will allow nothing
        images, _ = pdf_images(pdf, max_pages=20)
    if not source_text and not images:
        return StepResult(None, [], [f"{document['id']} has no text and no pages"], True)

    fields = {key: document.get(key) for key in ("title", "issuer", "effective", "replaces")}
    fields |= {"document_id": document["id"], "text": source_text}
    call = await client.call_model(
        "read_document", fields, DocumentRules, client.STRONG_MODEL, images=images, max_tokens=16000, timeout_s=60.0,
    )
    if call.data is None:
        return StepResult(None, [call.usage], [f"{document['id']} was not read"], True)

    good, problems = [], []
    for rule in call.data.rules:
        # The city's own details win over what the AI copied.
        rule.source_id, rule.issuer = document["id"], document["issuer"]
        rule.effective = document.get("effective") or rule.effective
        found = checks.rule_problems(rule, source_text, known_document_ids, document.get("replaces"))
        if found:
            problems += [f"{document['id']} section {rule.section}: {p}" for p in found]
            rule = rule.model_copy(update={"effect": "INFORMS", "bands": [], "replaces": [], "valid_until": None, "channel": None,
                                           "conditions": [f"{checks.NOT_USED} {'; '.join(found)}"]})
        good.append(rule)
    return StepResult(DocumentRules(rules=good), [call.usage], problems)
