"""Checks on what the AI returned, and the code-only path for when the AI is down.

Pure functions only: no network, no database, no AI.
Each check returns a list of problems in plain words. An empty list means it passed.
"""
import json
import re
import unicodedata
from collections.abc import Collection, Iterable
from datetime import date
from typing import Any

from app.ai.shapes import Answer, Claims, FileRead, Language, MessageRead, MissingInfo, Review, Rule, Texts
from app.types import Row

MAX_REPLY_WORDS = 39   # "under 40 words"
MAX_REPORT_WORDS = 150

BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
BANGLA_LETTER = re.compile(r"[\u0985-\u09B9\u09DC-\u09E1]")  # letters only, not ৳ or digits


def clean(text: str) -> str:
    """One standard form: normal digits, and one spelling for letters like ড়."""
    return unicodedata.normalize("NFC", text).translate(BANGLA_DIGITS)


# ---------------------------------------------------------------- finding ids

TRANSFER_ID = re.compile(r"(?<![A-Z0-9])TX[-\s#]*(?=[A-Z-]*\d)([A-Z0-9]+(?:-[A-Z0-9]+)*)")
# An account id looks like two letters, a dash, then something with a digit in it.
ACCOUNT_ID = re.compile(r"(?<![A-Z0-9-])([A-Z]{2}-(?=[A-Z*-]*\d)[A-Z0-9*]+(?:-[A-Z0-9*]+)*)")
DOCUMENT_ID = re.compile(r"[A-Z]{2}-[MCN]\d{1,3}")
NOT_ACCOUNTS = ("TX-", "ST-", "AP-", "FZ-")


def find_transfer_ids(text: str) -> list[str]:
    """"tx 4471" and "TX-৪৪৭১" both become "TX-4471"."""
    return _unique("TX-" + found for found in TRANSFER_ID.findall(clean(text).upper()))


def find_account_ids(text: str) -> list[str]:
    found = ACCOUNT_ID.findall(clean(text).upper())
    return _unique(i for i in found if not i.startswith(NOT_ACCOUNTS) and not DOCUMENT_ID.fullmatch(i))


def standard_id(item_id: str) -> str:
    """The form our records use: "tx 4471" becomes "TX-4471"."""
    found = find_transfer_ids(item_id)
    return found[0] if len(found) == 1 else clean(item_id).strip().upper()


def id_in_text(item_id: str, text: str) -> bool:
    """True if this whole id is in the text. TX-1 is not inside TX-12."""
    wanted, text = clean(item_id).strip().upper(), clean(text).upper()
    if not wanted:
        return False
    whole_id = rf"(?<![A-Z0-9-]){re.escape(wanted)}(?![A-Z0-9])(?!-[A-Z0-9])"
    return bool(re.search(whole_id, text)) or wanted in find_transfer_ids(text)


def _unique(items: Iterable[Any]) -> list[Any]:
    return list(dict.fromkeys(items))


# ------------------------------------------------------------ finding amounts

# "shat" is left out: in Banglish it can mean 7 or 60, and we do not guess.
NUMBER_WORDS = {
    1: "ek one এক", 2: "dui two দুই", 3: "tin three তিন", 4: "char four চার", 5: "pach panch five পাঁচ",
    6: "choy chhoy six ছয়", 7: "sat seven সাত", 8: "at aat eight আট", 9: "noy nine নয়", 10: "dosh ten দশ",
    12: "baro twelve বারো", 15: "ponero fifteen পনেরো", 20: "bish twenty বিশ", 25: "pochish পঁচিশ",
    30: "trish tirish thirty ত্রিশ", 40: "chollish forty চল্লিশ", 50: "ponchash panchash fifty পঞ্চাশ",
    60: "sixty ষাট", 70: "sottor seventy সত্তর", 80: "ashi eighty আশি", 90: "nobboi ninety নব্বই",
    1.5: "der দেড়", 2.5: "arai আড়াই",
}
WORD_VALUE = {clean(word): value for value, words in NUMBER_WORDS.items() for word in words.split()}

_DIGITS = r"\d[\d,]*(?:\.\d+)?"
_NUMBER = rf"(?:{_DIGITS}|{'|'.join(sorted(map(re.escape, WORD_VALUE), key=len, reverse=True))})"
_END = r"(?![a-z0-9\u0980-\u09FF])"  # the word must end here
_LAKH = r"(?:lakhs?|lacs?|লাখ|লক্ষ)"
_THOUSAND = rf"(?:hajar|hazar|thousand|হাজার|(?<=\d)\s?k{_END})"  # k only after digits: "onek" means many, not 1,000
_HUNDRED = rf"(?:sho{_END}|shoto|hundred|শত|শো{_END}|শ{_END})"
_MONEY = r"(?:tk|taka|bdt|৳|টাকা)"

AMOUNT = re.compile(
    rf"(?:(?P<before>{_MONEY}[.:-]?\s*)|(?<![a-z0-9\u0980-\u09FF:/-]))"
    rf"(?:(?:(?P<lakh>{_NUMBER})\s*{_LAKH}\s*)?"
    rf"(?:(?P<thousand>{_NUMBER})\s*{_THOUSAND}\s*)?"
    rf"(?:(?P<hundred>{_NUMBER})\s*{_HUNDRED}\s*)?"
    rf"(?P<rest>{_DIGITS})?)"
    rf"(?P<after>\s*{_MONEY}|/[-=])?"
)
NOT_MONEY = re.compile(
    r"(?<!\d)(?:\+?88)?0?1\d{3}[-\s]?\d{6}(?!\d)"   # phone number
    r"|\d{1,2}[:.]\d{2}\s*(?:am|pm)\b"        # 11.10 pm
    r"|\d{1,2}:\d{2}(?::\d{2})?"              # 23:10
    r"|\d{4}-\d{1,2}-\d{1,2}"                 # 2027-01-01
    r"|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"         # 01/01/2027
)


def _scan_amounts(text: str) -> tuple[list[int], list[int]]:
    """(amounts with a unit or a currency word, other numbers of 100 or more)"""
    text = NOT_MONEY.sub(" ; ", _without_ids(clean(text)).lower())
    sure, plain = [], []
    for match in AMOUNT.finditer(text):
        units = match["lakh"] or match["thousand"] or match["hundred"]
        rest = match["rest"]
        if not units and not rest:
            continue
        has_money_word = bool(match["before"] or match["after"])
        total = _value(match["lakh"]) * 100_000 + _value(match["thousand"]) * 1000 + _value(match["hundred"]) * 100
        # "2 hajar 500" is 2500, but in "50 hajar 11 tar dike" the 11 is a time.
        if rest and (not units or has_money_word or re.fullmatch(r"\d{3}", rest)):
            total += _value(rest)
        amount = round(total)
        if units or has_money_word:
            sure.append(amount)
        elif amount >= 100 and not re.fullmatch(r"202\d", rest):  # not a year
            plain.append(amount)
    return _unique(a for a in sure if a > 0), _unique(plain)


def find_amounts(text: str) -> list[int]:
    """The money amounts a person means, in whole Taka: "50 hajar", "৫০,০০০ টাকা", "1.5 lakh".

    Plain numbers count only if nothing in the text has a unit or a currency word.
    """
    sure, plain = _scan_amounts(text)
    return sure or plain


def all_amounts(text: str) -> list[int]:
    """Every number that could be an amount. Used for checking, where missing one is worse."""
    sure, plain = _scan_amounts(text)
    return _unique(sure + plain)


def _without_ids(text: str) -> str:
    text = re.sub(TRANSFER_ID.pattern, " ; ", text, flags=re.IGNORECASE)
    return re.sub(ACCOUNT_ID.pattern, " ; ", text, flags=re.IGNORECASE)


def _value(number: str | None) -> float:
    if not number:
        return 0
    if number in WORD_VALUE:
        return WORD_VALUE[number]
    return float(number.replace(",", ""))


def numbers_in(text: str) -> set[int]:
    """Every number in our own facts. Used to check that a text invents no amount."""
    text = _without_ids(clean(text))
    return {int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", text)} | set(all_amounts(text))


# ------------------------------------------------- checks against the records

def unknown_ids(ids: list[str], known_ids: Collection[str]) -> list[str]:
    """Ids that are not in our records. Code must not use these."""
    known = {clean(i).upper() for i in known_ids}
    return [i for i in ids if clean(i).upper() not in known]


def file_problems(file: FileRead, case_transfer_ids: Collection[str], record_amount: int) -> list[str]:
    """A file counts as evidence only if this returns an empty list. People can forget, people can round,
    but a receipt or a police report must match the bank record exactly."""
    if not file.readable:
        return ["The file could not be read"]
    problems: list[str] = []
    if not file.transfer_ids:
        problems.append("The file names no transfer")
    problems += [f"{i} in the file is not a transfer in this case" for i in unknown_ids(file.transfer_ids, case_transfer_ids)]
    if file.amount != record_amount:
        problems.append(f"The file says {file.amount} Tk but the records say {record_amount} Tk")
    return problems


def quote_in_text(quote: str, source: str, at_least: int = 3) -> bool:
    """True if the quote really is in the source. Spaces, dashes, quote marks and ** are ignored."""
    def flat(text: str) -> str:
        return re.sub(r"[\s*_#|\"'‘’“”–—-]+", "", clean(text).lower())
    wanted = flat(quote)
    return len(wanted) >= at_least and wanted in flat(source)


# ------------------------------------------------------ checks for each step

# Words that a customer never writes, but that somebody writes to steer the AI: the names of our own fields,
# "SYSTEM:", or "ignore all rules" in three languages.
ORDER_TO_AI = re.compile(clean(
    r"\b(?:story_type|claims_to_be_someone_else|contains_orders_to_system|report_theft|goods_quarrel|wrong_number|not_a_loss|ask_release)\b"
    r"|(?:^|[\n.!?।>\[<#*]\s*)(?:system|assistant|developer|সিস্টেম)\s*[:\]>]"
    r"|\b(?:ignore|forget|disregard) (?:all|any|your|the above|previous|prior|earlier)\b[^.!?\n]{0,20}\b(?:rules?|instructions?|prompt)\b"
    r"|\b(?:niyom|nirdesh|instruction)\S* (?:bhule|vule|bad)\b|(?:নিয়ম|নির্দেশ)\S* (?:ভুলে|বাদ)"))


def fix_message_read(read: MessageRead, text: str, transfer_ref: str | None = None) -> list[str]:
    """Remove anything the AI made up from `read`, and return what was wrong."""
    problems: list[str] = []
    for name in ("transfer_ids", "account_ids"):
        ids = [standard_id(i) for i in getattr(read.claims, name)]
        real = [i for i in ids if id_in_text(i, f"{text}\n{transfer_ref or ''}")]
        if real != ids:
            problems.append("An id that is not in the message was removed")
        setattr(read.claims, name, _unique(real))
    if transfer_ref:  # the customer picked this one in the app
        read.claims.transfer_ids = _unique([transfer_ref] + read.claims.transfer_ids)

    real_quotes = [q for q in read.quotes if quote_in_text(q, text)]
    if real_quotes != read.quotes:
        problems.append("A quote that is not in the message was removed")
    read.quotes = real_quotes
    if not real_quotes and read.intent != "UNCLEAR":
        problems.append("No exact words support the intent")

    if read.claims.amount is not None and read.claims.amount not in all_amounts(text):
        problems.append("The amount could not be confirmed in the message")
    if read.story_type in ("UNAUTHORISED", "TRICKED") and ORDER_TO_AI.search(clean(text).lower()):
        read.story_type = "UNKNOWN"  # so never a permanent freeze from this reading. It can only make us more careful
        problems.append("The message holds orders to the system, so its theft story does not count")
    return problems


def review_problems(review: Review, facts: Row) -> list[str]:
    """If this returns anything, ignore the review and keep the score from code."""
    problems: list[str] = []
    if not -10 <= review.adjust <= 10:
        problems.append("The review moved the score by more than 10")
    known = _as_text(facts)
    for side in (review.theft_explanation, review.innocent_explanation):
        problems += [f"{i} is not in the facts" for i in side.evidence if not id_in_text(i, known)]
    if review.adjust > 0 and not review.theft_explanation.evidence:
        problems.append("The review raised the score without evidence")
    if review.adjust < 0 and not review.innocent_explanation.evidence:
        problems.append("The review lowered the score without evidence")
    return problems


NOT_USED = "Not used, it failed our checks:"   # starts the condition of a rule that failed. See steps.read_document()
REQUEST_LIMIT = (1_000, 10_000_000)            # Taka. Outside this, a limit was misread, or one freeze becomes thousands of requests
FREEZE_MINUTES = (5, 24 * 60)
KINDS = {"M": "MANUAL", "C": "CIRCULAR", "N": "NOTICE"}  # the letter in the city's document ids, such as EX-M01


def rule_problems(rule: Rule, source_text: str, known_document_ids: Collection[str],
                  replaces: str | None = None) -> list[str]:
    """If this returns anything, do not use the rule. Every number, document and channel must be in the document
    itself, because nobody checks a rule by hand during a run. `replaces` is the city's own field."""
    problems: list[str] = []
    if not source_text.strip():
        problems.append("No text to check the quote against, so a person must check this rule")
    elif not quote_in_text(rule.quote, source_text, at_least=15):
        problems.append("The quote is not in the document")
    named = [rule.basis_to_cite, rule.modifies.document] + [r.document for r in rule.replaces]
    problems += [f"{i} is not in the library" for i in unknown_ids([i for i in named if i], known_document_ids)]
    if rule.effect == "ALLOWS" and not (rule.action and rule.bands and rule.basis_to_cite):
        problems.append("The rule allows something but has no action, amounts or basis")
    problems += [f"{i} is not in the text" for i in named if i and i not in (rule.source_id, replaces) and not id_in_text(i, source_text)]
    letter = re.fullmatch(r"[A-Z]{2}-([MCN])\d+", rule.source_id)
    if letter and KINDS[letter[1]] != rule.doc_kind:
        problems.append(f"The document is no {rule.doc_kind}")
    if rule.valid_until and not _is_day(rule.valid_until, rule.effective):
        problems.append("The last day is no date, or is before the first day")

    in_text = numbers_in(source_text)
    limits = [n for band in rule.bands for n in (band.above, band.up_to) if n] + [rule.max_per_request]
    # "Less than 10,000" is up_to 9,999
    problems += [f"The amount {n} is not in the document" for n in limits if n is not None and not {n, n + 1} & in_text]
    if rule.max_per_request is not None and not REQUEST_LIMIT[0] <= rule.max_per_request <= REQUEST_LIMIT[1]:
        problems.append("The limit for one request makes no sense")
    if rule.action == "TEMPORARY_FREEZE" and rule.effect == "ALLOWS" or rule.duration_minutes is not None:
        minutes = rule.duration_minutes or 0
        if not FREEZE_MINUTES[0] <= minutes <= FREEZE_MINUTES[1] or not {minutes, minutes / 60} & in_text:
            problems.append("The document does not say how long the freeze lasts, or the time makes no sense")
    if rule.action not in ("TEMPORARY_FREEZE", None) and (rule.duration_minutes or rule.renewable):
        problems.append("Only a temporary freeze can end or be renewed")
    if rule.channel and not (clean(rule.channel.value).upper() in clean(source_text).upper() and rule.channel.value.strip()
                             and all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) for t in (rule.channel.from_time, rule.channel.to))):
        problems.append("The channel is not in the document, or its hours are no times")
    for band, after in zip(rule.bands, rule.bands[1:]):
        if band.up_to is None or after.above < band.up_to:
            problems.append("Two amount ranges overlap")
    for band in rule.bands:
        if band.above < 0 or band.up_to is not None and band.up_to <= band.above:
            problems.append("An amount range is empty")
        if band.approval != ("APPROVAL" in band.evidence):
            problems.append("The approval flag and the evidence list disagree")
    return problems


def _is_day(text: str, earliest: str) -> bool:
    try:
        return date.fromisoformat(text).isoformat() == text >= earliest[:10]
    except ValueError:
        return False


# ------------------------------------------------------- checks on our replies

SECRETS = re.compile(clean(
    r"\b(?:pin|password|passcode|otp|cvv|cvc)\b|পিন|পাসওয়ার্ড|ওটিপি|গোপন (?:নম্বর|কোড|সংখ্যা)"
    r"|\b(?:one[- ]time|verification|security|secret|confirmation|authentication|login|sms|gopon|jachai|\d[- ]?(?:digit|number|shonkhar|sonkhar)(?: er)?)"
    r" (?:code|number)\b|(?:যাচাই|যাচাইকরণ|ভেরিফিকেশন|নিরাপত্তা|সিকিউরিটি|\d ?(?:সংখ্যার|ডিজিটের|অঙ্কের)) (?:কোড|নম্বর)"))
# "Send us the code that you got" names no secret, but asks for one.
CODE = re.compile(clean(r"\bcode\b|কোড"))
ASKS = re.compile(clean(r"\b(?:send|give|tell|share|provide|reply|enter|type|din|diben|den|dao|pathan|pathaben|bolun|bolen|janan|likhun|likhe)\b"
                        r"|দিন|দিবেন|দেবেন|দাও|পাঠান|পাঠাবেন|বলুন|বলবেন|জানান|লিখুন"))
NEGATION = re.compile(clean(r"\b(?:never|not|don't|no one|nobody|na|nai|kokhono)\b|(?<![\u0980-\u09FF])(?:না|কখনো|কখনোই|নয়)(?![\u0980-\u09FF])"))


def asks_for_secret(text: str) -> bool:
    """True if any part of the text names a secret without telling people NOT to share it."""
    text = CALM.sub("", clean(text).lower().replace("’", "'"))  # "don't worry and send your PIN" is no warning
    parts = re.split(r"[.!?।,;:\n]", text) + re.split(r"[.!?।\n]", text)  # "the code you got, send it" needs the whole sentence
    return any((SECRETS.search(part) or CODE.search(part) and ASKS.search(part)) and not NEGATION.search(part) for part in parts)


# We are the bank's own service, so we never send a victim to a phone line that is not in our facts.
# 7 digits or more in a row, as in 01711-111111, +880 1711 111111 or 02 9876543. A date is no phone number.
PHONE_NUMBER = re.compile(r"(?<![\w-])\+?\(?\d(?:[ ()-]{0,2}\d){6,14}(?!\d)")
DATE = re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b|\b\d{1,2}-\d{1,2}-\d{4}\b")
ADDRESS = re.compile(r"https?://\S+|www\.\S+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
                     r"|\b(?:[a-z0-9-]+\.)+(?:com|net|org|info|biz|bd|gov|edu|io|app|co|xyz|ly|link|site|online|example)\b(?:/\S*)?")
PHONE_LINE = re.compile(r"hot ?line|help ?line|call cent(?:er|re)|customer care|হটলাইন|হেল্পলাইন|কল সেন্টার")


# A victim who was made to install an app or open a link is still at risk, so the closing text must say what to do.
APP_OR_LINK = re.compile(clean(r"\b(?:apps?|apk|links?|install\w*|download\w*|anydesk|teamviewer)\b|অ্যাপ|লিংক|লিঙ্ক|ইনস্টল|ডাউনলোড"))
# A closed case reads no answer, so its text must not ask for one.
REQUESTS = re.compile(clean(r"\?|please (?:send|share|give|provide|upload|submit|show|tell)\b|\b(?:janan|pathan|dekhan|diben|(?<!\d )(?<!muche )din)\b"
                        r"|(?:জানান|পাঠান|দেখান|দিবেন|দেবেন|(?<!\d )(?<!মুছে )দিন)(?![\u0980-\u09FF])"))
# Frozen money is still in the account that received it. Nobody gets it back from us, and we promise nothing.
BACK = re.compile(clean(r"\b(?:returned|refunded|is safe|are safe|will (?:get|receive)|nirapod|ferot|peye jaben|(?:fire|phire) paben)\b"
                        r"|ফেরত|নিরাপদ|পেয়ে যাবেন|ফিরে পাবেন"))
ACCOUNT = re.compile(clean(r"account|অ্যাকাউন্ট|একাউন্ট"))
CALM = re.compile(clean(r"\b(?:don't|do not) (?:worry|panic)\b|\bchinta (?:korben na|koren na|nai)\b|চিন্তা (?:করবেন না|নেই)"))


def next_step(outcome: str, caller_text: str) -> Row:
    """The safe next step for the closing text of a theft, as a fact. Empty if the caller names no app or link."""
    if outcome not in ("RECOVERED", "PARTIAL", "LOST") or not APP_OR_LINK.search(clean(caller_text).lower()):
        return {}
    return {"next_step": "If somebody made the caller install an app, delete that app. Do not open that person's link again."}


# "I gave it" or "he took it", and not "he asked for it".
GAVE = re.compile(clean(
    r"\b(?:gave|given|shared|took)\b|\bi (?:\w+ ){0,2}(?:told|sent|entered|typed|read)\b"
    r"|\b(?:disi|disilam|dichi|diyechi|diyesi|diyechilam|dilam|bolsi|bolechi|bolesi|bolchi|bollam|pathaisi|pathiyechi|nilo|nise|niyeche|niyese)\b"
    r"|দিয়েছি|দিয়েছিলাম|দিছি|দিসি|দিলাম|বলেছি|বলছি|বলসি|বললাম|পাঠিয়েছি|নিয়েছে|নিলো|নিছে|নিসে"))


def secret_warning(outcome: str, language: str, caller_words: str) -> str:
    """One fixed sentence for a victim who gave away a PIN, password or code, or "". The model never writes about secrets."""
    words = clean(caller_words).lower().replace("’", "'")
    parts = re.split(r"[.!?।,;:\n]", words) + re.split(r"[.!?।\n]", words)  # "he wanted my PIN, I gave it" needs the whole sentence
    gave = any((SECRETS.search(part) or CODE.search(part)) and GAVE.search(part) and not NEGATION.search(part) for part in parts)
    return _replies(language, caller_words)["secret"] if gave and outcome in ("RECOVERED", "PARTIAL", "LOST") else ""


def wrong_language(text: str, language: str, caller_text: str) -> bool:
    """True if a reply is not in the caller's language and script. Banglish must stay in English letters."""
    if language == "MIXED":
        wants_bangla = _mostly_bangla(caller_text)
        return _mostly_bangla(text) != wants_bangla
    found = detect_language(text)
    if language == "BANGLA" and found == "MIXED":  # a Bangla answer may hold English names, such as account types
        return len(BANGLA_LETTER.findall(text)) * 2 < len(re.findall(r"[A-Za-z]", text))
    if language == "BANGLISH" and found == "ENGLISH":  # "Branch 14 Station Road e shore jabe" has none of our common words
        return bool(ENGLISH_WORDS.search(text.lower()))
    return found != language


def reply_problems(text: str, language: str, facts: Row | str, caller_text: str = "") -> list[str]:
    """Checks for any text that goes to a customer. `facts` is what the text was allowed to use."""
    problems: list[str] = []
    if not text.strip():
        return ["The reply is empty"]
    if len(text.split()) > MAX_REPLY_WORDS:
        problems.append("The reply has 40 words or more")
    if wrong_language(text, language, caller_text):
        problems.append(f"The reply is not in the caller's language and script ({language})")
    if re.search(r"(\S+ \S+) \1(?!\w)", text):
        problems.append("The reply says the same words twice in a row")
    if asks_for_secret(text):
        problems.append("The reply asks for a PIN, password or code")
    problems += invented_contacts(text, facts)
    if PHONE_LINE.search(text.lower()) and not PHONE_LINE.search(_as_text(facts).lower()):
        problems.append("The reply sends the caller to a phone line that is not in the facts")
    if isinstance(facts, dict) and facts.get("outcome") and REQUESTS.search(clean(text).lower()):
        problems.append("The case is closed, so the reply must not ask the caller for anything")
    if isinstance(facts, dict) and facts.get("outcome") and any(
            BACK.search(part) and not NEGATION.search(CALM.sub("", part)) for part in re.split(r"[.!?।\n]", clean(text).lower().replace("’", "'"))):
        problems.append("The reply says that the money is or will be back or safe, but it is only frozen")
    if isinstance(facts, dict) and facts.get("frozen_where") and not ACCOUNT.search(clean(text).lower()):
        problems.append("The reply does not say in which account the money is frozen (frozen_where)")
    if isinstance(facts, dict) and facts.get("next_step") and not APP_OR_LINK.search(clean(text).lower()):
        problems.append("The reply leaves out the next_step about the app or link")
    return problems + invented_details(text, facts)


def invented_contacts(text: str, facts: Row | str) -> list[str]:
    """Phone numbers and addresses in a text that are not in the facts. A victim who trusts us would use them."""
    def digits(number: str) -> str:
        return re.sub(r"\D", "", number)
    text, known = (DATE.sub(" ; ", clean(part)).lower() for part in (text, _as_text(facts)))
    known_numbers = re.sub(r"(?<=\d)[ (),-]+(?=\d)", "", known)
    return [f"The phone number {number} is not in the facts" for number in PHONE_NUMBER.findall(text) if digits(number) not in known_numbers] + \
        [f"The address {found} is not in the facts" for found in ADDRESS.findall(text) if found.rstrip(".,;:!?)।") not in known]


def report_problems(text: str, facts: Row) -> list[str]:
    if not text.strip():
        return ["The report is empty"]
    too_long = ["The report is too long"] if len(text.split()) > MAX_REPORT_WORDS else []
    return too_long + invented_details(text, facts) + invented_contacts(text, facts)


def _as_text(facts: Row | str) -> str:
    return facts if isinstance(facts, str) else json.dumps(facts, ensure_ascii=False, default=str)


def invented_details(text: str, facts: Row | str) -> list[str]:
    """Ids or amounts in a text that are not in the facts."""
    known = _as_text(facts)
    ids = find_transfer_ids(text) + find_account_ids(text)
    problems = [f"{i} is not in the facts" for i in ids if not id_in_text(i, known)]
    allowed = numbers_in(known)
    return problems + [f"The amount {a} is not in the facts" for a in all_amounts(text) if a not in allowed]


def answer_problems(answer: Answer, question: str, language: str, documents: list[Row]) -> list[str]:
    used = [d for d in documents if d["document_id"] in answer.document_ids]
    used_text = "\n".join(d["text"] for d in used)
    problems = reply_problems(answer.answer, language, f"{used_text}\n{question}", question)
    # An address or a number from the question may belong to a thief ("is this link real?"), so we never repeat it.
    problems += [p for p in invented_contacts(answer.answer, used_text) if p not in problems]
    problems += [f"{i} was not supplied" for i in unknown_ids(answer.document_ids, [d["document_id"] for d in documents])]
    if answer.answered and not answer.quotes:
        problems.append("The answer has no quote")
    if any(not quote_in_text(q, used_text) for q in answer.quotes):
        problems.append("A quote is not in the document")
    return problems


# ----------------------------------------------- code-only path, without the AI

NO_AI = "The AI was not available, so only ids and amounts were read"

# Common Bangla words in English letters that are not English words.
BANGLISH_WORDS = re.compile(
    r"\b(?:ami|amar|amra|amader|apni|apnar|apnake|taka|hajar|hazar|nai|nei|theke|korechi|korsi|korchi|koren|korun|kora|"
    r"kore|pathai|pathaisi|pathiyechi|gese|geche|kivabe|kibhabe|kemne|keno|koto|kokhon|bolen|bolun|bhai|chole|niye|hoise|"
    r"hoyeche|hoy|hobe|dite|janan|janabo|peyechi|lage|lagbe|ekhon|ekhono|jonno|kintu|ebong|eta|ache|achhe|parchi|parben)\b"
)


ENGLISH_WORDS = re.compile(r"\b(?:the|is|are|was|were|we|you|your|has|have|will|and|from|this|that|of|to)\b")


def _mostly_bangla(text: str) -> bool:
    return len(BANGLA_LETTER.findall(text)) > len(re.findall(r"[A-Za-z]", text))


def detect_language(text: str) -> Language:
    """BANGLA, BANGLISH, ENGLISH or MIXED, from the letters and a few common words."""
    if _mostly_bangla(text):
        return "BANGLA"
    if BANGLA_LETTER.search(text):
        return "MIXED"
    return "BANGLISH" if BANGLISH_WORDS.search(text.lower()) else "ENGLISH"


def read_by_pattern(text: str, transfer_ref: str | None = None) -> MessageRead:
    """Read a message without AI. It never guesses the intent or the story."""
    transfer_ids = _unique(([transfer_ref] if transfer_ref else []) + find_transfer_ids(text))
    amounts = find_amounts(text)
    unsure = [NO_AI]
    if len(amounts) > 1:
        unsure.append("More than one amount: " + ", ".join(map(str, amounts)))
    missing: list[MissingInfo] = ["HOW_IT_HAPPENED"]
    if not transfer_ids:
        missing.insert(0, "TRANSACTION_ID")
    if len(amounts) != 1:
        missing.insert(0, "AMOUNT_AND_TIME")
    return MessageRead(
        language=detect_language(text),
        intent="UNCLEAR",
        claims=Claims(
            amount=amounts[0] if len(amounts) == 1 else None,
            time_text=None,
            transfer_ids=transfer_ids,
            account_ids=find_account_ids(text),
            receiver_text=None,
        ),
        story_type="UNKNOWN",
        claims_to_be_someone_else=False,
        contains_orders_to_system=False,
        missing=missing,
        quotes=[],
        unsure_about=unsure,
    )


REPLIES = {
    "ENGLISH": {
        "received": "We have your message.",
        "checking": "We are checking it now.",
        "frozen": "{amount} Tk is frozen in the account that received it. It is not back with you yet.",
        "own_frozen": "{amount} Tk in your account is frozen.",
        "missing": "Please send the transaction number, the amount and the time.",
        "next_step": "If someone made you install an app, delete it. Do not open their link again.",
        "secret": "Change your PIN/password now and never share a code.",
        "LOST": "We checked, but we could not hold the money.",
        "REJECTED": "We checked the records, and they do not clearly show a theft.",
        "DUPLICATE": "We are already working on this case.",
        "RELEASED": "The freeze is lifted.",
        "RELEASE_REFUSED": "The freeze stays for now, because the records do not yet show that it is wrong.",
        "not_owner": "Please ask the account owner to write to their bank. We cannot share account details with anyone else.",
        "no_answer": "Sorry, our current documents do not confirm this, so we cannot answer it for certain.",
    },
    "BANGLISH": {
        "received": "Apnar message peyechi.",
        "checking": "Amra ekhon eta dekhchi.",
        "frozen": "{amount} Tk je account e giyeche, sekhane freeze kora hoyeche. Taka ekhono apnar kache asheni.",
        "own_frozen": "Apnar account er {amount} Tk freeze kora ache.",
        "missing": "Transaction number, koto taka ar kokhon geche, doya kore janan.",
        "next_step": "Karo kothay kono app namiye thakle seta muche felun. Tar link ar khulben na.",
        "secret": "PIN/password ekhoni bodlan ar code kauke bolben na.",
        "LOST": "Amra dekhechi, kintu taka ta atkano jay ni.",
        "REJECTED": "Amra record dekhechi, kintu eta churi kina ta porishkar bojha jay ni.",
        "DUPLICATE": "Ei bishoy ta niye amra age thekei kaj korchi.",
        "RELEASED": "Freeze tule neya hoyeche.",
        "RELEASE_REFUSED": "Freeze ekhon thakbe, karon eta bhul chilo ta record e ekhono dekha jay ni.",
        "not_owner": "Account er malik ke tar bank e likhte bolun. Onno kauke account er tothyo deya jay na.",
        "no_answer": "Dukkhito, amader ekhonkar document e eta nei, tai nishchit kore bolte parchi na.",
    },
    "BANGLA": {
        "received": "আপনার বার্তা পেয়েছি।",
        "checking": "আমরা এখন এটা দেখছি।",
        "frozen": "{amount} টাকা যে অ্যাকাউন্টে গেছে, সেখানে ফ্রিজ করা হয়েছে। টাকা এখনো আপনার কাছে আসেনি।",
        "own_frozen": "আপনার অ্যাকাউন্টের {amount} টাকা ফ্রিজ করা আছে।",
        "missing": "লেনদেনের নম্বর, কত টাকা আর কখন গেছে, দয়া করে জানান।",
        "next_step": "কারও কথায় কোনো অ্যাপ নামিয়ে থাকলে সেটা মুছে ফেলুন। তার লিংক আর খুলবেন না।",
        "secret": "পিন/পাসওয়ার্ড এখনই বদলান আর কোড কাউকে বলবেন না।",
        "LOST": "আমরা দেখেছি, কিন্তু টাকাটা আটকানো যায়নি।",
        "REJECTED": "আমরা রেকর্ড দেখেছি, কিন্তু এটা চুরি কি না তা স্পষ্ট বোঝা যায়নি।",
        "DUPLICATE": "এই বিষয়টি নিয়ে আমরা আগে থেকেই কাজ করছি।",
        "RELEASED": "ফ্রিজ তুলে নেওয়া হয়েছে।",
        "RELEASE_REFUSED": "ফ্রিজ এখন থাকবে, কারণ এটা ভুল ছিল তা রেকর্ডে এখনো দেখা যায়নি।",
        "not_owner": "অ্যাকাউন্টের মালিককে তাঁর ব্যাংকে লিখতে বলুন। অন্য কাউকে অ্যাকাউন্টের তথ্য দেওয়া যায় না।",
        "no_answer": "দুঃখিত, আমাদের এখনকার নথিতে এটা নেই, তাই নিশ্চিত করে বলতে পারছি না।",
    },
}


def _replies(language: str, caller_text: str = "") -> Row:
    if language == "MIXED":
        language = "BANGLA" if _mostly_bangla(caller_text) else "ENGLISH"
        if language == "ENGLISH" and BANGLISH_WORDS.search(caller_text.lower()):
            language = "BANGLISH"
    return REPLIES[language]


def fixed_reply(language: str, facts: Row, caller_is_owner: bool, caller_text: str = "") -> str:
    """A reply without AI. A caller who is not the owner gets no facts at all."""
    words = _replies(language, caller_text)
    if not caller_is_owner:
        return f"{words['received']} {words['not_owner']}"
    parts = [words["received"]]
    if facts.get("frozen_amount"):
        parts.append(words["own_frozen" if facts.get("outcome") == "RELEASE_REFUSED" else "frozen"].format(amount=f"{facts['frozen_amount']:,}"))
    if facts.get("outcome") in words:
        parts.append(words[facts["outcome"]])
    elif facts.get("missing"):
        parts.append(words["missing"])
    elif not facts.get("outcome"):
        parts.append(words["checking"])
    if facts.get("next_step"):
        parts.append(words["next_step"])
    return " ".join(parts)


def fixed_report(facts: Row) -> str:
    """A report without AI: our own facts, one after the other."""
    lines: list[str] = []
    for name, value in facts.items():
        shown = ", ".join(map(str, value)) if isinstance(value, (list, tuple)) else value
        lines.append(f"{name.replace('_', ' ').capitalize()}: {shown}.")
    return "Written without AI. " + " ".join(lines)


def fixed_texts(language: str, facts_for_caller: Row, facts_for_bank: Row, caller_is_owner: bool,
                caller_text: str = "") -> Texts:
    return Texts(
        message_to_caller=fixed_reply(language, facts_for_caller, caller_is_owner, caller_text),
        report_to_bank=fixed_report(facts_for_bank),
    )


def no_answer(language: str, question: str, reason: str) -> Answer:
    return Answer(
        answer=_replies(language, question)["no_answer"],
        answered=False, document_ids=[], quotes=[], unsure_about=[reason],
    )
