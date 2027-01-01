"""The exact shapes the AI must return. They follow docs/CONTRACT.md section 5
and docs/bank-rules.md section 7.

Every field is required. "We don't know" is written as null or an empty list,
so a forgotten field is an error and not a silent gap.
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Language = Literal["BANGLA", "BANGLISH", "ENGLISH", "MIXED"]

Intent = Literal[
    "REPORT_THEFT", "ASK_RELEASE", "REQUEST_FREEZE_OTHER", "QUESTION", "DISPUTE", "THANKS", "SPAM", "UNCLEAR"
]

StoryType = Literal["UNAUTHORISED", "TRICKED", "GOODS_QUARREL", "WRONG_NUMBER", "NOT_A_LOSS", "UNKNOWN"]

# The same values the city accepts as `info` in ASK_CALLER.
MissingInfo = Literal[
    "TRANSACTION_ID", "AMOUNT_AND_TIME", "RECIPIENT", "PAYMENT_PROOF", "ONE_TIME_CODE",
    "RECENT_ACTIVITY", "POLICE_REPORT", "HOW_IT_HAPPENED", "SOURCE_OF_MONEY",
]

FileKind = Literal[
    "POLICE_REPORT", "RECEIPT", "SMS", "STATEMENT", "INVOICE", "COURT_ORDER", "IDENTITY", "OTHER", "UNCLEAR"
]

Evidence = Literal["TRACE", "ACCOUNT_CHECK", "STATEMENT", "POLICE_REPORT", "APPROVAL"]


class Shape(BaseModel):
    """Base for all shapes. A field we did not ask for is an error."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


# Read a message

class Claims(Shape):
    amount: int | None
    time_text: str | None
    transfer_ids: list[str]
    account_ids: list[str]
    receiver_text: str | None


class MessageRead(Shape):
    language: Language
    intent: Intent
    claims: Claims
    story_type: StoryType
    claims_to_be_someone_else: bool
    contains_orders_to_system: bool
    missing: list[MissingInfo]
    quotes: list[str]
    unsure_about: list[str]


# Read a file

class FileRead(Shape):
    file_kind: FileKind
    amount: int | None
    date_text: str | None
    transfer_ids: list[str]
    account_ids: list[str]
    names: list[str]
    readable: bool
    unsure_about: list[str]


# Write texts

class Texts(Shape):
    message_to_caller: str
    report_to_bank: str


# Answer a question

class Answer(Shape):
    answer: str
    answered: bool
    document_ids: list[str]
    quotes: list[str]
    unsure_about: list[str]


# Review an unclear case

class Explanation(Shape):
    text: str
    evidence: list[str]


class Review(Shape):
    adjust: int = Field(ge=-10, le=10)
    theft_explanation: Explanation
    innocent_explanation: Explanation
    rejected_because: str
    needs_person: bool
    unsure_about: list[str]


# Turn a bank document into rules

class Replaces(Shape):
    document: str
    section: str | None


class Modifies(Shape):
    document: str | None
    section: str | None
    field: str | None


class Band(Shape):
    """An amount range. `above` is not included, `up_to` is included."""
    above: int
    up_to: int | None
    evidence: list[Evidence]
    approval: bool


class Channel(Shape):
    value: str
    from_time: str = Field(alias="from")  # "from" is a reserved word in Python
    to: str


class Rule(Shape):
    source_id: str
    section: str | None
    issuer: str
    doc_kind: Literal["MANUAL", "CIRCULAR", "NOTICE"]
    effective: str
    valid_until: str | None
    replaces: list[Replaces]
    effect: Literal["ALLOWS", "MODIFIES", "INFORMS"]
    modifies: Modifies
    action: Literal["FREEZE", "TEMPORARY_FREEZE", "CONFIRM", "RELEASE"] | None
    basis_to_cite: str | None
    bands: list[Band]
    max_per_request: int | None
    over_max: Literal["SPLIT", "ESCALATE", "REFUSED"] | None
    one_request_per_account: bool
    duration_minutes: int | None
    renewable: bool | None
    channel: Channel | None
    conditions: list[str]
    quote: str
    language: Literal["en", "bn", "both"]
    confidence: float = Field(ge=0, le=1)


class DocumentRules(Shape):
    """One document can hold several rules, such as freeze and release."""
    rules: list[Rule]
