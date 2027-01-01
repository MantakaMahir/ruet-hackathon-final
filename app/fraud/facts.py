"""Turn city API data into the `facts` that score.py reads. Pure functions, no network.

Banks that are not connected answer with view "LIMITED" and leave fields out. A missing field
never becomes a guess: the fact stays None or False, and "unsure_about" says why.

    rows  = transfers_from_list(account_json, transfer_list_json)
    trace = trace_run(thefts, all_rows)
    score_account(account_facts(account_json, rows, trace, now))
"""

from collections.abc import Sequence
from datetime import date, datetime, timedelta

from app.fraud.score import (
    AMOUNT_TOLERANCE,
    BIG_TIMES_OF_MONTH,
    EMPTY_SHARE,
    FAST_MINUTES,
    FAST_SHARE,
    FEW_TRANSFERS,
    FREEZE_BAR,
    MANY_COUNT,
    MOSTLY_SHARE,
    NEW_DAYS,
    REGULAR_PAYMENTS,
    REGULAR_SHARE,
    SLOWER_MINUTES,
    SMALL_SHARE_OF_MONTH,
    TONIGHT_HOURS,
    UNUSUAL_TIMES,
    average_month_in,
    innocent_check,
    is_shop_like,
    past_months,
    split_tonight,
)
from app.fraud.trace import CASH, TraceResult
from app.types import Row

# ---------------------------------------------------------------- transfers

def transfer_from_lookup(row: Row) -> Row:
    """GET /transfers/{ref} -> one row for trace_run()."""
    return {**row, "at": datetime.fromisoformat(row["at"])}


def transfers_from_list(account: Row, listing: Row) -> list[Row]:
    """GET /accounts/{id}/transfers -> rows for trace_run(), match_claim() and the builders here.

    account: the account JSON.  listing: the whole answer.
    Adds "dir" and "dealt_before". The other account is None when the bank hides it: look the
    ref up with GET /transfers/{ref} and pass both rows to trace.one_per_ref() to fill it in.
    """
    rows: list[Row] = []
    for item in listing["transfers"]:
        here = (account["account_id"], account["bank"])
        there = (CASH if item["other_bank"] == CASH else item.get("other"), item["other_bank"])
        source, target = (here, there) if item["dir"] == "OUT" else (there, here)
        rows.append({"ref": item["ref"], "at": datetime.fromisoformat(item["at"]), "amount": item["amount"],
                     "from_account": source[0], "from_bank": source[1],
                     "to_account": target[0], "to_bank": target[1],
                     "memo": item.get("memo"), "dir": item["dir"],
                     "dealt_before": item.get("dealt_before")})
    return rows


def add_receiver_details(transfers: list[Row], accounts: dict[str, Row]) -> list[Row]:
    """Add the receiver's account type and owner, so innocent_check() can recognise a college.
    accounts: {account_id: account JSON} for the receivers we looked up."""
    return [{**t, "to_type": accounts.get(t["to_account"], {}).get("type"),
             "to_owner": accounts.get(t["to_account"], {}).get("owner")} for t in transfers]


def stop_at_innocent(transfers: list[Row], innocent_accounts: set[str]) -> list[Row]:
    """The trail stops at an honest shop, agent or college: drop what they pay out themselves.
    Use it on the transfers before trace_run(), with accounts whose innocent_check is proven."""
    return [t for t in transfers if t["from_account"] not in innocent_accounts]


# ---------------------------------------------------------------- facts for score_theft

def caller_fits(claim: Row, payer: Row, own_accounts: list[str], words: str) -> bool:
    """The light check that city notice CN-02 asks for before a freeze: may this caller report this payment?

    Anyone may report a theft from somebody else's account, and a family member often writes first. But the number
    of a transfer alone proves nothing. So a caller who does not own the account must say that it is somebody
    else's, and must also know the amount, the account or its owner.

    claim:         the AI's "claims", and "for_somebody_else" (its "claims_to_be_someone_else"). match_claim() was
                   sure, so a claimed amount fits the records
    payer:         the account JSON of the account that paid
    own_accounts:  the accounts of the login, which is always true
    words:         everything this caller wrote
    """
    if payer["account_id"] in own_accounts:
        return True
    # The login leaves out accounts at banks that are not connected, so such an account may be the caller's own.
    if not claim.get("for_somebody_else") and payer["view"] != "LIMITED":
        return False
    return bool(claim["amount"] or payer["account_id"] in (claim.get("account_ids") or [])
                or payer.get("owner") and payer["owner"].lower() in words.lower())


def theft_facts(claim: Row, match: Row, story_type: str, sender: Row, sender_transfers: list[Row],
                other_victims: int = 0, files: Sequence[Row] = ()) -> Row:
    """Facts for score_theft().

    claim, match:      the AI's "claims" and the match_claim() answer for it
    sender:            the victim's account JSON
    sender_transfers:  its rows from transfers_from_list()
    other_victims:     how many other separate victims reported the same receiver
    files:             what the AI read in each file: [{"amount", "transfer_ids", "readable", ...}]
    """
    stolen = [t for t in sender_transfers if t["ref"] in match["refs"]]
    unsure = [] if match["sure"] else [match["why"]]
    if set(claim.get("transfer_ids") or []) - {t["ref"] for t in sender_transfers}:
        unsure.append("The caller named a transfer that is not in this account's records")
    first_payment = unusual = None
    known_receiver = False
    wrong_file = wrong_amount = False
    if stolen:
        start = min(t["at"] for t in stolen)
        earlier = [t for t in sender_transfers if t["at"] < start]
        known = {t["to_account"] for t in earlier} | {t["from_account"] for t in earlier}
        # A limited list only says "dealt_before". A full list shows the earlier payments.
        first_payment = any(t["to_account"] not in known if t["dealt_before"] is None
                            else not t["dealt_before"] for t in stolen)

        # Scammers often ask for a small payment first. So only payments before tonight that are not tiny count.
        known_receiver = all(REGULAR_PAYMENTS <= sum(
            old["to_account"] == t["to_account"] and old["amount"] >= REGULAR_SHARE * t["amount"]
            and start - old["at"] > timedelta(hours=TONIGHT_HOURS) for old in earlier) for t in stolen)

        usual = max((t["amount"] for t in earlier if t["dir"] == "OUT"), default=0)
        months = past_months(sender, stolen)
        if not usual and months:            # a limited list has no earlier days, only totals
            usual = sum(m["in"] + m["out"] for m in months) / max(1, sum(m["count"] for m in months))
        if usual:
            unusual = match["total"] > UNUSUAL_TIMES * usual
        else:
            unsure.append("The sender has no earlier payments to compare this amount with")

        refs, amounts = set(match["refs"]), {t["amount"] for t in stolen} | {match["total"]}
        wrong_file = any((read["transfer_ids"] and not refs & set(read["transfer_ids"]))
                         or (read["amount"] and read["amount"] not in amounts) for read in files)
        if wrong_file:
            unsure.append("A file does not match the bank's records")
        claimed = claim.get("amount") or match["total"]
        wrong_amount = abs(match["total"] - claimed) > claimed * AMOUNT_TOLERANCE
    return {"claim_matches": match["sure"], "story_type": story_type,
            "first_payment": first_payment, "known_receiver": known_receiver, "unusual_amount": unusual,
            "other_victims": other_victims, "records_disagree": wrong_file or wrong_amount,
            "unsure_about": unsure}


# ---------------------------------------------------------------- facts for score_account

def account_facts(account: Row, transfers: list[Row], trace: TraceResult, now: datetime,
                  account_scores: dict[str, int] | None = None, other_confirmed_case: bool = False,
                  other_victims: int = 0, freezes: Sequence[Row] = ()) -> Row:
    """Facts for score_account().

    account, transfers:   the account JSON, and its rows from transfers_from_list()
                          (through add_receiver_details() if it paid money on)
    trace:                the trace_run() result for the whole run
    now:                  city time now
    account_scores:       {account_id: total} for accounts already scored in this run
    other_confirmed_case: True if it was already part of another confirmed case of this run
    other_victims:        how many other separate victims paid this case's first receivers
    freezes:              the same freezes that trace_run() got. They hold the stolen part, so what the account spends
                          after that is its own money, and no sign against it
    """
    mine = account["account_id"]
    scores = account_scores or {}
    arrivals = [hop for hop in trace.hops if hop["to_account"] == mine]
    months = past_months(account, transfers)
    facts = {
        "first_receiver": any(hop["hop"] == 1 for hop in arrivals),
        "is_new": (now.date() - date.fromisoformat(account["opened"][:10])).days < NEW_DAYS
                  or sum(m["count"] for m in months) < FEW_TRANSFERS,
        "other_confirmed_case": other_confirmed_case,
        "paid_by_suspect": any(scores.get(hop["from_account"], 0) >= FREEZE_BAR for hop in arrivals),
        "shop_like": is_shop_like(account, transfers),
        "innocent": innocent_check(account, transfers),
        "limited_view": account["view"] == "LIMITED", "bank": account.get("bank"), "unsure_about": [],
    }
    changed = account.get("sim_changed")
    if changed and now - datetime.fromisoformat(changed) <= timedelta(hours=72):
        facts["sim_changed"] = True
        facts["unsure_about"].append("The SIM on this account changed in the last 72 hours")
    facts["other_victims"] = facts["first_receiver"] and other_victims
    if not arrivals:
        return facts

    start = min(hop["at"] for hop in arrivals)
    stolen = sum(hop["stolen_amount"] for hop in arrivals)
    new_in = [t for t in transfers if t["dir"] == "IN" and t["at"] >= start]
    new_out = [t for t in transfers if t["dir"] == "OUT" and t["at"] >= start]
    ours = [f for f in freezes if f["account_id"] == mine]
    stolen_refs = {hop["transfer_ref"] for hop in trace.hops if hop["from_account"] == mine}
    own_money = [t for t in new_out if t["ref"] not in stolen_refs and any(f["since"] <= t["at"] for f in ours)]
    new_out = [t for t in new_out if t not in own_money]
    sent = sum(t["amount"] for t in new_out)
    cashed = sum(t["amount"] for t in new_out if t["to_account"] == CASH)

    def left_within(minutes: int, hop: Row) -> bool:
        end = hop["at"] + timedelta(minutes=minutes)
        return sum(t["amount"] for t in new_out if hop["at"] <= t["at"] <= end) >= FAST_SHARE * hop["stolen_amount"]

    fast = any(left_within(FAST_MINUTES, hop) for hop in arrivals)

    earlier, tonight = split_tonight(transfers)
    known = ({t["from_account"] for t in earlier} | {t["to_account"] for t in earlier} | {CASH}) - {None}

    def strangers(rows: list[Row], side: str) -> int:      # a hidden account counts as one of its own
        return len({t[side] or t["ref"] for t in rows if t[side] not in known and not t["dealt_before"]})

    if account.get("balance") is not None:
        kept = max(account["balance"] + sum(t["amount"] for t in own_money), sum(f["amount"] for f in ours))
        empty = sent > 0 and kept <= EMPTY_SHARE * stolen
    else:
        empty = sent >= (1 - EMPTY_SHARE) * stolen
    return {
        **facts,
        "mostly_stolen": stolen >= MOSTLY_SHARE * sum(t["amount"] for t in new_in),
        "sent_on_fast": fast,
        "sent_on_in_an_hour": not fast and any(left_within(SLOWER_MINUTES, hop) for hop in arrivals),
        "many_accounts": strangers([t for t in tonight if t["dir"] == "IN"], "from_account") >= MANY_COUNT
                         or strangers(new_out, "to_account") >= MANY_COUNT,
        # Whoever pays can split a payment. So it is a sign only if one of the other receivers passed the money on.
        "split_at_start": any(other["to_account"] != mine and other["case_id"] == hop["case_id"]
                              and abs(other["at"] - hop["at"]) <= timedelta(minutes=FAST_MINUTES)
                              and sum(on["stolen_amount"] for on in trace.hops if on["from_account"] == other["to_account"]
                                      and on["case_id"] == hop["case_id"]) >= FAST_SHARE * other["stolen_amount"]
                              for hop in arrivals if hop["hop"] == 1 for other in trace.hops if other["hop"] == 1),
        "emptied": empty or cashed >= MOSTLY_SHARE * stolen,
        "far_above_usual": stolen > BIG_TIMES_OF_MONTH * average_month_in(account, transfers) > 0,
        "small_share": stolen <= SMALL_SHARE_OF_MONTH * average_month_in(account, transfers),
    }
