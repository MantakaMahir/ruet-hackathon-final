"""Two scores from 0 to 100: was this money stolen, and is this account part of it?

Pure functions, no network, no database. The same points apply to every bank and account.
The `facts` dicts are built by app/fraud/facts.py from city API data.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import combinations

from app.types import Row

# ---------------------------------------------------------------- points, caps and bars
# Our assumptions, to tune on the Test Runner. Change them here only.

# Was this money stolen?
CLAIM_MATCHES = 40          # the bank's own records show the payment
STOLEN_STORY = 25           # the caller describes a theft or a trick
FIRST_PAYMENT = 15          # most victims have no past with the thief
UNUSUAL_AMOUNT = 10         # bigger than this sender normally pays
OTHER_VICTIM = 20           # a second, separate person reports the same receiver
GOODS_QUARREL = -40         # a late or bad delivery is a quarrel, not a theft
RECORDS_DISAGREE = -30      # the claim or a file says something the records do not

# Is this account part of it?
FIRST_RECEIVER = 50         # the stolen money went straight here
MOSTLY_STOLEN = 30          # half or more of a later receiver's new money is stolen
SENT_ON_FAST = 25           # thieves move money before the victim notices
SENT_ON_IN_AN_HOUR = 15     # in real mule accounts over half had left within an hour (RUSI, 2025)
NEW_ACCOUNT = 15            # no past to compare with
MANY_ACCOUNTS = 15          # collecting from strangers, or splitting to many
EMPTIED = 10                # nothing is left, or it became cash
OTHER_CONFIRMED_CASE = 30   # already part of another confirmed theft in this run
PAID_BY_SUSPECT = 20        # the money came straight from an account we already scored high
NO_INNOCENT_RECORD = 15     # we looked for an innocent reason and no record supports one
OFFICER_SIGN = 15           # a bank officer said that such an account should have been frozen, or minus 15: is honest
SHOP_LIKE = -30             # long, steady trade is hard to fake
SMALL_SHARE = -20           # the stolen part is tiny next to its normal flow

# Caps: these beat the points.
INNOCENT_CAP = 29           # below every bar: refuse or just answer
NO_MATCH_CAP = 49           # no matching payment, so never a freeze, but we may ask
KNOWN_RECEIVER_CAP = 49     # paid this receiver regularly before: rent or family, so ask, never freeze
NO_SIGN_CAP = 64            # only the caller points at this account, so never a permanent freeze
UNKNOWN_STORY_CAP = 64      # no clear story, so never a permanent freeze
CORRECTION_CAP = 64         # a bank officer said that this very account is honest, so never a permanent freeze

# Bars, used by decide.py.
FREEZE_BAR = 65             # waiting loses the money, and a wrong freeze can be released
TEMPORARY_BAR = 50          # a temporary freeze ends by itself, so its bar is lower
ASK_BAR = 30                # below this there is nothing worth asking
REVIEW_LIMIT = 10           # a review may move the score a little, never decide it
STRONG_BAR = 80             # "strong signs" on the page. From here a weak warning sign alone marks no case as unsure

# What the words above mean in numbers, used by facts.py and trace.py.
AMOUNT_TOLERANCE = 0.10     # people round amounts when they are upset
CLAIM_HOURS = 24            # without a transfer id, only look at the last day
CLAIM_TRANSFERS = 4         # most payments we add up for one claim
MAX_HOPS = 5                # further on, too little of the trail is certain
FAST_MINUTES = 10           # "sends on fast"
SLOWER_MINUTES = 60         # "within an hour"
FAST_SHARE = 0.70           # and how much of it has to leave
MOSTLY_SHARE = 0.50         # "half or more of its new money"
BIG_TIMES_OF_MONTH = 3      # stolen money of this many normal months at once does not fit the account
SMALL_SHARE_OF_MONTH = 0.10 # "small next to its normal flow"
EMPTY_SHARE = 0.10          # what may stay behind in an emptied account
UNUSUAL_TIMES = 1.5         # times the sender's largest earlier payment
NEW_DAYS = 60               # "new account"
FEW_TRANSFERS = 5           # "almost no history", over all past months
MANY_COUNT = 3              # one or two strangers is normal, three in a night is a sign
TONIGHT_HOURS = 12          # "tonight", counted back from the newest transfer
SHOP_MONTHS = 3             # past months needed before trade counts as steady
SHOP_COUNT = 10             # transfers a month a working shop or agent has at least
STEADY_TIMES = 3            # the best month may be this many times the weakest
USUAL_SHARE_OF_MONTH = 0.5  # one payment above half a normal month is not ordinary trade
REGULAR_PAYMENTS = 2        # earlier payments from one sender that suggest they know each other
REGULAR_SHARE = 0.10        # each at least this share of the new payment: small test payments prove nothing

# Warning signs in the bank's records. Most of them a caller cannot make. One they can: a payment far above what the
# account normally gets. We accept that risk, because thieves borrow old, normal accounts (docs/decision.md, liar check).
RECORD_SIGNS = {
    "is_new": "the account is new or almost unused",
    "many_accounts": "it dealt with many unrelated accounts tonight",
    "emptied": "it was emptied or cashed out",
    "other_confirmed_case": "money from another case is frozen on it",
    "other_victims": "other customers reported the same receiver",
    "paid_by_suspect": "a suspicious account paid it",
    "sim_changed": "its SIM changed in the last 72 hours",
    "split_at_start": "the victim's money went to several accounts within minutes, and one of them passed it on",
    "far_above_usual": f"this is over {BIG_TIMES_OF_MONTH} times what it normally gets in a month",
}
# An honest account can show these too, after one unlucky payment. So they never stop a release that the records prove.
WEAK_SIGNS = ("is_new", "other_victims", "paid_by_suspect", "sim_changed", "split_at_start", "far_above_usual")
# One unlucky payment can give these to an honest account. All others are what the account did itself, or a second
# victim, and they outweigh an officer who called such an account honest.
UNLUCKY_SIGNS = ("is_new", "paid_by_suspect", "sim_changed", "split_at_start", "far_above_usual")
STOLEN_STORIES = ("UNAUTHORISED", "TRICKED")
INNOCENT_STORIES = ("WRONG_NUMBER", "NOT_A_LOSS")
TRADE_TYPES = ("BUSINESS", "MERCHANT", "SHOP")
SCHOOL_WORDS = ("UNIVERSITY", "COLLEGE", "SCHOOL", "INSTITUTE", "EDUCATION",
                "বিশ্ববিদ্যালয়", "বিশ্ববিদ্যালয়", "কলেজ", "স্কুল")
FEE_WORDS = ("FEE", "SEMESTER", "TUITION", "ADMISSION", "ফি", "সেমিস্টার", "ভর্তি")
# ------------------------------------------------------------------------------------

# Shown on the step. No reason to call the whole case unsure: it says what we could not see, not that we may be wrong.
NOT_CONNECTED = "is not connected, so owner, balance and notes are hidden"
MAY_BE_HONEST = "The receiver may be honest: an honest account can show these signs too."


@dataclass
class Score:
    total: int                                          # 0 to 100, after any cap
    points: list[Row] = field(default_factory=list)          # [{"why", "points"}], for the case page
    capped_by: str | None = None                               # the cap that holds the total down, or None
    unsure_about: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- gate 1: find the payment

def match_claim(claim: Row, victim_transfers: list[Row], now: datetime) -> Row:
    """Find the payments the caller means. Gate 1: freeze only when "sure" is True.

    claim:            the "claims" the AI read: {"amount", "transfer_ids", "account_ids", ...}.
                      Add the message's own transfer_ref to transfer_ids first.
    victim_transfers: rows from facts.transfers_from_list() for the victim's own accounts.
                      Incoming rows are ignored.
    now:              city time now.

    "total" is the amount in the records, never the claimed one. When "sure" is False, "refs" is
    only our best guess (or empty), "why" says what is wrong, and the caller should be asked.
    """
    sent = [t for t in victim_transfers if t.get("dir") != "IN" and t["at"] <= now]
    amount = claim.get("amount")
    named_ids = claim.get("transfer_ids") or []
    named = [t for t in sent if t["ref"] in named_ids]

    if named:
        if not amount:
            return _match(named, True, "The records show the named transfer")
        if _close(named, amount):
            return _match(named, True, "The records show the named transfer and amount")

    if not amount:
        return _match([], False, "No transfer and no amount to look for")

    # Look for payments that add up to the claim. They must include any named transfer.
    recent = [t for t in sorted(sent, key=lambda t: t["at"], reverse=True)
              if t not in named and now - t["at"] <= timedelta(hours=CLAIM_HOURS)]
    accounts = claim.get("account_ids") or []
    pool = ([t for t in recent if t["to_account"] in accounts] or recent)[:12]
    groups: list[tuple[tuple[bool, bool, int], list[Row]]] = []
    for size in range(CLAIM_TRANSFERS + 1):
        for others in combinations(pool, size):
            group = named + list(others)
            if not group or not _close(group, amount):
                continue
            exact = sum(t["amount"] for t in group) == amount
            one_receiver = len({t["to_account"] or t["ref"] for t in group}) == 1
            if exact or one_receiver:       # a rough mix of people is only a coincidence
                groups.append(((len(group) > 1, not exact, len(group)), group))
    if groups:
        best_rank = min(rank for rank, _ in groups)
        best = [group for rank, group in groups if rank == best_rank]
        # One payment that fits roughly, but several that fit exactly: 47,000 to a friend, or 2 x 25,000 to a thief?
        if best_rank[:2] == (False, True):
            best += [group for rank, group in groups if rank[:2] == (True, False)]
        if len(best) > 1:
            return _match(best[0], False, f"{len(best)} different payments fit this amount")
        return _match(best[0], True, f"{len(best[0])} payment(s) in the records fit the amount")

    if named:
        return _match(named, False, "The named transfer has a different amount in the records")
    return _match([], False, "No payment in the records fits this amount")


def _close(transfers: list[Row], amount: int) -> bool:
    return abs(sum(t["amount"] for t in transfers) - amount) <= amount * AMOUNT_TOLERANCE


def _match(transfers: list[Row], sure: bool, why: str) -> Row:
    return {"refs": [t["ref"] for t in transfers],
            "total": sum(t["amount"] for t in transfers), "sure": sure, "why": why}


# ---------------------------------------------------------------- the two scores

def score_theft(facts: Row) -> Score:
    """Was this money stolen? `facts` comes from facts.theft_facts():

    claim_matches (bool)     match_claim() was sure
    story_type (str)         the AI's story_type, such as "TRICKED"
    first_payment (bool)     the sender never dealt with this receiver before. None = not known
    known_receiver (bool)    the sender paid every one of these receivers at least twice before tonight, and no tiny amounts
    unusual_amount (bool)    larger than this sender normally pays. None = not known
    other_victims (int)      other separate victims who reported the same receiver
    records_disagree (bool)  the claim or a file does not fit the records
    unsure_about (list)      sentences to show on the case page
    """
    story = facts.get("story_type") or "UNKNOWN"
    points = _points([
        (facts.get("claim_matches"), CLAIM_MATCHES, "The transfer in the records matches the claim"),
        (story in STOLEN_STORIES, STOLEN_STORY, "The caller describes a theft or a trick"),
        (facts.get("first_payment"), FIRST_PAYMENT, "First payment ever to this receiver"),
        (facts.get("unusual_amount"), UNUSUAL_AMOUNT, "Unusual amount for this sender"),
        (facts.get("other_victims"), OTHER_VICTIM, "Another separate victim paid the same receiver"),
        (story == "GOODS_QUARREL", GOODS_QUARREL, "A quarrel over goods or a late delivery"),
        (facts.get("records_disagree"), RECORDS_DISAGREE, "The claim or a file disagrees with the records"),
    ])
    caps: list[tuple[int, str]] = []
    if story in INNOCENT_STORIES:
        caps.append((INNOCENT_CAP, "The caller's own story is not a theft"))
    if not facts.get("claim_matches"):
        caps.append((NO_MATCH_CAP, "No payment in the records matches the claim yet"))
    if facts.get("known_receiver"):
        caps.append((KNOWN_RECEIVER_CAP, "The customer paid this receiver regularly before"))
    if story not in STOLEN_STORIES + INNOCENT_STORIES + ("GOODS_QUARREL",):
        caps.append((UNKNOWN_STORY_CAP, "The story is not clear"))
    return _score(points, caps, facts.get("unsure_about"))


def score_account(facts: Row) -> Score:
    """Is this account part of the theft? `facts` comes from facts.account_facts():

    first_receiver (bool)       the stolen money went straight here
    mostly_stolen (bool)        half or more of its new money is stolen (later receivers)
    sent_on_fast (bool)         70% or more left within 10 city minutes
    sent_on_in_an_hour (bool)   the same within 60 city minutes, when it was not fast
    sim_changed (bool)          the SIM changed in the last 72 hours. No points, but a warning sign
    other_victims (int)         other separate victims paid it. No points here: the theft score has them
    is_new (bool)               new, or almost no history
    many_accounts (bool)        many unrelated senders, or split to many accounts
    far_above_usual (bool)      the stolen money is over 3 times what it normally gets in a month. Only a sign
    split_at_start (bool)       the victim's money went to several accounts within minutes. Only a sign
    emptied (bool)              emptied or cashed out
    other_confirmed_case (bool) already in another confirmed case of this run
    paid_by_suspect (bool)      paid directly by an account that scored 65 or more
    shop_like (bool)            long, steady trade
    small_share (bool)          the stolen part is small next to its normal flow
    innocent (dict)             the result of innocent_check()
    correction (dict)           a bank officer's correction that fits, from corrections.find_correction(), or None
    limited_view (bool)         the bank is not connected, so some records are hidden
    bank (str)                  the account's bank, to name it in "unsure_about"
    unsure_about (list)         sentences to show on the case page
    """
    innocent = facts.get("innocent") or {}
    first = facts.get("first_receiver")
    moved_on = facts.get("sent_on_fast") or facts.get("sent_on_in_an_hour")
    officer_says = facts["correction"]["verdict"] if correction_counts(facts) else None
    points = _points([
        (first, FIRST_RECEIVER, "First receiver of the stolen money"),
        (not first and facts.get("mostly_stolen"), MOSTLY_STOLEN, "Half or more of its new money is stolen"),
        (facts.get("sent_on_fast"), SENT_ON_FAST, "Sent most of it on within minutes"),
        (facts.get("sent_on_in_an_hour"), SENT_ON_IN_AN_HOUR, "Sent most of it on within an hour"),
        (facts.get("is_new"), NEW_ACCOUNT, "New account, or almost no history"),
        (facts.get("many_accounts"), MANY_ACCOUNTS, "Many unrelated senders, or split to many accounts"),
        (facts.get("emptied"), EMPTIED, "Emptied or cashed out"),
        (facts.get("other_confirmed_case"), OTHER_CONFIRMED_CASE, "Already in another confirmed case"),
        (facts.get("paid_by_suspect"), PAID_BY_SUSPECT, "Paid directly by an account with a high score"),
        (innocent.get("unsupported"), NO_INNOCENT_RECORD, "No record supports an innocent explanation"),
        (officer_says == "FREEZE", OFFICER_SIGN, "A bank officer said that such an account should have been frozen"),
        # One officer's view of one account must not stop every later freeze on accounts like it, so it only counts some points.
        (officer_says == "HONEST", -OFFICER_SIGN, "A bank officer said that such an account is honest"),
        # An account that passes stolen money on gets nothing for its age: most real mule accounts are old.
        (facts.get("shop_like") and not moved_on, SHOP_LIKE, "Long, steady, shop-like history"),
        (facts.get("small_share"), SMALL_SHARE, "The stolen part is small next to its normal flow"),
    ])
    # Steady trade explains one stolen payment, or a few small ones, but not that several victims paid much of it.
    explained = innocent.get("proven") and (facts.get("small_share") or not facts.get("other_victims"))
    caps = [(INNOCENT_CAP, innocent["explanation"])] if explained else []
    if not has_sign(facts):
        caps.append((NO_SIGN_CAP, "The bank's records show no warning sign on this account"))
    if correction_caps(facts):
        caps.append((CORRECTION_CAP, "A bank officer said that this account is honest"))
    unsure = list(facts.get("unsure_about") or []) + list(innocent.get("unsure_about") or [])
    if facts.get("limited_view"):
        unsure.insert(0, f"{facts.get('bank') or 'This bank'} {NOT_CONNECTED}")
    return _score(points, caps, unsure)


def signs_in_words(facts: Row) -> str:
    """The warning signs that are true, as one sentence for the case page. Some of them give no points."""
    words = [text for sign, text in RECORD_SIGNS.items() if facts.get(sign)]
    return f"Warning signs in the records: {'; '.join(words)}." if words else ""


def warning_signs(facts: Row) -> list[str]:
    """The names of all warning signs that the bank's records show on this account."""
    return [sign for sign in ("sent_on_fast", "sent_on_in_an_hour", *RECORD_SIGNS) if facts.get(sign)]


def has_sign(facts: Row) -> bool:
    """Do the records show a warning sign? City notice CN-02: a SIM change alone is no sign of fraud."""
    return bool(set(warning_signs(facts)) - {"sim_changed"})


def correction_counts(facts: Row) -> bool:
    """Does the officer's correction change the score? Only as far as the bank's records allow: "honest" never covers a
    stronger sign that the officer had not seen, and "should have been frozen" never counts without a sign."""
    signs, correction = set(warning_signs(facts)), facts.get("correction")
    if not correction:
        return False
    return signs <= {*UNLUCKY_SIGNS, *correction["signs"]} if correction["verdict"] == "HONEST" else bool(signs)


def correction_caps(facts: Row) -> bool:
    """Does "honest" also rule out a permanent freeze? Only on the judged account itself, and only without a stronger sign."""
    return bool(correction_counts(facts) and facts["correction"]["verdict"] == "HONEST"
                and facts["correction"]["same_account"] and set(warning_signs(facts)) <= set(UNLUCKY_SIGNS))


def has_strong_sign(facts: Row) -> bool:
    """True if the bank's records show more than what can also happen to an honest account."""
    return bool(facts.get("sent_on_fast") or facts.get("sent_on_in_an_hour")
                or any(facts.get(sign) for sign in RECORD_SIGNS if sign not in WEAK_SIGNS))


def _points(rows: Sequence[tuple[bool | int | None, int, str]]) -> list[Row]:
    return [{"why": why, "points": points} for true, points, why in rows if true]


def _score(points: list[Row], caps: list[tuple[int, str]], unsure_about: list[str] | None) -> Score:
    total = max(0, min(100, sum(row["points"] for row in points)))
    capped_by = None
    if caps:
        cap, why = min(caps)                # only the lowest cap matters
        # The two hard caps are named even below the cap, so decide() lets no review lift them.
        if total > cap or cap <= NO_MATCH_CAP:
            total, capped_by = min(total, cap), why
    return Score(total, points, capped_by, list(dict.fromkeys(unsure_about or [])))


# ---------------------------------------------------------------- the innocent explanation

def innocent_check(account: Row, transfers: list[Row]) -> Row:
    """Look for the best innocent reason for the money, and the record that proves it.

    account:   the account JSON from GET /accounts/{account}
    transfers: its rows from facts.transfers_from_list(). For a fee paid to a college, pass them
               through facts.add_receiver_details() first, or the college cannot be checked.

    Returns the contract's four keys, plus "unsupported": True when everything was checked and
    no record supports an innocent reason. score_account() gives points for that one.
    "regular_sender": the sender paid this account before, in usual amounts. That proves the source
    for a release, but not in a trace: one thief's account may pay another regularly.
    """
    mine = account["account_id"]
    earlier, tonight = split_tonight(transfers)
    paid_in = [t for t in tonight if t["to_account"] == mine]
    paid_out = [t for t in tonight if t["from_account"] == mine]
    received = sum(t["amount"] for t in paid_in)
    sent = sum(t["amount"] for t in paid_out)

    # 1. An honest shop keeps tonight's money. An honest agent's moves both ways every month.
    trades = is_shop_like(account, transfers)
    if trades:
        agent = "AGENT" in account["type"].upper()
        usual = USUAL_SHARE_OF_MONTH * average_month_in(account, transfers)
        ordinary = all(t["amount"] <= usual for t in (tonight if agent else paid_in))
        if agent:
            honest = all(m["out"] >= MOSTLY_SHARE * m["in"] for m in past_months(account, transfers))
        else:
            honest = sent < FAST_SHARE * received
        if ordinary and honest:
            return _innocent(True, "An honest shop or agent: long, steady trade in its past months",
                             [mine] + _refs(paid_in))

    # 2. A fee paid on to a college. A personal account may use any name, so its type counts too.
    to_school = [t for t in paid_out if _has_word(t.get("to_type"), TRADE_TYPES + SCHOOL_WORDS)
                 and _has_word(f"{t['to_type']} {t['to_owner']}", SCHOOL_WORDS)]
    if received and sum(t["amount"] for t in to_school) >= FAST_SHARE * received:
        return _innocent(True, "The money was paid on to a school or college", _refs(to_school))

    # Nothing is proven. Say what supports an innocent reason, or what could not be checked.
    if trades:
        return _innocent(False, "Perhaps a shop or agent sale", [mine],
                         ["It trades steadily, but tonight's money does not look like its usual trade"])
    biggest = max(paid_in, key=lambda t: t["amount"], default={})
    sender = biggest.get("from_account")
    regular = [t for t in earlier if sender and t["from_account"] == sender]
    if len(regular) >= REGULAR_PAYMENTS or biggest.get("dealt_before"):
        usual = len(regular) >= REGULAR_PAYMENTS and \
            biggest["amount"] <= UNUSUAL_TIMES * max(t["amount"] for t in regular)
        return _innocent(False, "Regular earlier payments from the same sender, such as salary, family or rent"
                         if usual else "Perhaps family, rent, a loan or salary", _refs(regular or [biggest]),
                         ["The sender and this account have dealt with each other before, so this may be a private matter"], regular_sender=usual)
    unchecked = [t for t in paid_out if not t["to_account"]
                 or (_has_word(t["memo"], FEE_WORDS) and not t.get("to_type"))]
    if unchecked:
        return _innocent(False, "Perhaps a fee or another real payment", _refs(unchecked),
                         ["We could not check who received the money this account sent on"])
    return _innocent(False, "We looked for a shop sale, agent work, a fee or earlier payments, "
                            "and no record supports one", [mine], unsupported=True)


def _innocent(proven: bool, explanation: str, evidence: list[str], unsure_about: Sequence[str] = (),
              unsupported: bool = False, regular_sender: bool = False) -> Row:
    return {"proven": proven, "explanation": explanation, "evidence": evidence,
            "unsure_about": list(unsure_about), "unsupported": unsupported, "regular_sender": regular_sender}


def _refs(transfers: list[Row]) -> list[str]:
    return [t["ref"] for t in transfers]


def _has_word(text: str | None, words: tuple[str, ...]) -> bool:
    return any(word in (text or "").upper() for word in words)


# ---------------------------------------------------------------- an account's history

def split_tonight(transfers: list[Row]) -> tuple[list[Row], list[Row]]:
    """Split rows into (earlier, tonight), counted back from the newest one."""
    if not transfers:
        return [], []
    start = max(t["at"] for t in transfers) - timedelta(hours=TONIGHT_HOURS)
    return [t for t in transfers if t["at"] < start], [t for t in transfers if t["at"] >= start]


def past_months(account: Row, transfers: list[Row]) -> list[Row]:
    """Monthly totals before this month, so tonight's stolen money is not called history."""
    this_month = max((t["at"].strftime("%Y-%m") for t in transfers), default="9999")
    return [m for m in account["monthly"] if m["month"][:7] < this_month]


def average_month_in(account: Row, transfers: list[Row]) -> float:
    months = past_months(account, transfers)
    return sum(m["in"] for m in months) / len(months) if months else 0


def is_shop_like(account: Row, transfers: list[Row]) -> bool:
    """Long, steady trade. Only for shop and agent accounts: a personal account with a long
    history may have been sold (the lesson in the library's fraud circular)."""
    months = past_months(account, transfers)
    totals = [m["in"] for m in months]
    return (_has_word(account["type"], TRADE_TYPES + ("AGENT",)) and len(months) >= SHOP_MONTHS
            and min(m["count"] for m in months) >= SHOP_COUNT
            and 0 < max(totals) <= STEADY_TIMES * min(totals))
