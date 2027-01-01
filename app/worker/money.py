"""Look accounts up and follow stolen money through the run. Lookups are free, so we always read fresh."""
import asyncio
from datetime import timedelta
from urllib.parse import quote

from app.city.client import CityError
from app.fraud.facts import add_receiver_details, caller_fits, stop_at_innocent, transfer_from_lookup, transfers_from_list
from app.fraud.score import AMOUNT_TOLERANCE, MAX_HOPS, SMALL_SHARE_OF_MONTH, average_month_in, innocent_check, match_claim
from app.fraud.trace import CASH, TraceResult, one_per_ref, trace_run
from app.types import Row
from app.worker.clock import city_now
from app.worker.database import all_rows, db, the_row
from app.worker.jobs import real_now
from app.worker.run_state import RunState

HOLDING = ("STARTING", "ACTIVE", "UNDER_REVIEW")  # freeze states that (may) hold money
TRACE_AGE = timedelta(seconds=3)
SECOND_PAYMENT_WITHIN = timedelta(minutes=10)


async def look_up(run: RunState, account_id: str) -> tuple[Row, list[Row]]:
    """The account and its transfers, with hidden receivers filled in where the city tells us."""
    safe_id = quote(account_id, safe="")  # a caller may have written it, so it must not change the address
    account, listing = await asyncio.gather(
        run.get(f"/accounts/{safe_id}"), run.get(f"/accounts/{safe_id}/transfers"))
    rows = transfers_from_list(account, listing)
    hidden = [row["ref"] for row in rows if not row["from_account"] or not row["to_account"]]
    new = [ref for ref in hidden if ref not in run.transfers]  # a past transfer never changes, so one lookup is enough
    for ref, row in zip(new, await asyncio.gather(*[run.get(f"/transfers/{ref}") for ref in new])):
        run.transfers[ref] = transfer_from_lookup(row)
    return account, one_per_ref(rows + [run.transfers[ref] for ref in hidden])


def live_freezes(account: Row) -> list[Row]:
    """Freezes that hold money. A bank that is not connected shows only the ones we asked for."""
    return [f for f in account.get("freezes", account.get("own_freezes", [])) if f["status"] in HOLDING]


def holding_since(run_key: str) -> list[Row]:
    """Our freezes that hold money now, and since when. What an account spends after that is its own money."""
    return all_rows("SELECT account_id, amount, since FROM freezes WHERE run_key = %s AND since IS NOT NULL"
                    " AND status IN ('ACTIVE', 'UNDER_REVIEW')", run_key)


async def find_payment(run: RunState, claim: Row, accounts: list[str], words: str) -> Row:
    """match_claim() over the caller's own accounts, and the payer's account if they name a transfer.

    words   everything the caller wrote, for caller_fits(). Without that check, anybody could name a stranger's
            transfer and get its receiver frozen
    Adds "payer" and "rows", the account the money left and its transfers, and "stranger": the caller named a
    payment from an account that is not theirs."""
    found = dict(zip(accounts, await asyncio.gather(*[look_up(run, account_id) for account_id in accounts])))
    for ref in claim["transfer_ids"]:
        if not any(row["ref"] == ref for _, rows in found.values() for row in rows):
            try:
                payer = (await run.get(f"/transfers/{quote(ref, safe='')}"))["from_account"]
                found[payer] = await look_up(run, payer)
            except CityError as problem:
                if problem.status != 404:
                    raise
    rows = [row for _, rows in found.values() for row in rows]
    match = match_claim(claim, rows, city_now(run.row()))
    payers = {row["from_account"] for row in rows if row["ref"] in match["refs"]}
    if match["sure"] and not all(caller_fits(claim, found[account_id][0], accounts, words)
                                 for account_id in payers & found.keys()):
        match = match_claim(claim, [row for account_id in accounts for row in found[account_id][1]], city_now(run.row()))
        if not match["sure"]:
            match["why"] = "The caller does not own the account that paid, and did not show that they know of this payment"
    payer = next((row["from_account"] for row in rows if row["ref"] in match["refs"]), None)
    if match["sure"] and not claim["amount"]:
        match = add_second_payments(match, [row for row in rows if row["from_account"] == payer])
    return {**match, "stranger": bool(payers - set(accounts)),
            "payer": found[payer][0] if payer else None, "rows": found[payer][1] if payer else []}


def add_second_payments(match: Row, sent: list[Row]) -> Row:
    """A caller who names one payment and no amount may have lost more. Thieves often pay twice, so a payment
    of similar size within minutes of the named one, to somebody new, belongs to the same theft."""
    named = [row for row in sent if row["ref"] in match["refs"]]
    start = min(row["at"] for row in named)
    known = {row["to_account"] for row in sent if row["at"] < start - SECOND_PAYMENT_WITHIN}
    more = [row for row in sent if row not in named and row["to_account"] not in known | {CASH}
            and any(abs(row["at"] - one_named["at"]) <= SECOND_PAYMENT_WITHIN
                    and row["amount"] >= one_named["amount"] / 2 for one_named in named)]
    if not more:
        return match
    return {**match, "refs": match["refs"] + [row["ref"] for row in more],
            "total": match["total"] + sum(row["amount"] for row in more),
            "why": f"{match['why']}. {len(more)} more payment(s) left within minutes, to somebody new"}


async def same_theft_keys(run: RunState, amount: int | None, text: str) -> list[str]:
    """Someone reports for another person, often without ids. It is the same theft as an open case if the
    amount fits and the message names the owner of the account that lost the money."""
    found: list[str] = []
    for row in all_rows("SELECT key FROM case_keys JOIN cases USING (run_key, case_id) WHERE run_key = %s AND status = 'OPEN'"
                        " AND key LIKE 'account %%' AND stolen_amount > 0 AND abs(stolen_amount - %s) <= %s",
                        run.key, amount or 0, (amount or 0) * AMOUNT_TOLERANCE):
        owner = (await run.get(f"/accounts/{row['key'].removeprefix('account ')}")).get("owner")
        if owner and owner.lower() in text.lower():
            found.append(row["key"])
    return found


async def follow_money(run: RunState) -> tuple[TraceResult, dict[str, tuple[Row, list[Row]]]]:
    """Trace every theft of the run. Returns the trace and {account_id: (account, its transfers)}.

    Cases that ask within a few seconds of each other share one trace, or lookups alone would pass the city's
    limit of 10 requests a second. What counts is when a case asked, not when its turn came: one trace can take
    5 seconds, and at the end of a run every open case asks at the same moment."""
    asked = real_now()
    async with run.tracing:
        thefts = all_rows(
            "SELECT case_id, key AS transfer_ref FROM case_keys JOIN cases USING (run_key, case_id) WHERE run_key = %s"
            " AND key NOT LIKE '%% %%' AND (status = 'OPEN' OR outcome NOT IN ('REJECTED', 'DUPLICATE'))"
            " ORDER BY key", run.key)
        moved = the_row("SELECT max(received_at_real) AS at FROM events WHERE run_key = %s AND kind = 'TRANSFER_SEEN'",
                    run.key)["at"]
        if run.last_trace:
            started, old_thefts, answer = run.last_trace
            if thefts == old_thefts and asked - started < TRACE_AGE and not (moved and moved > started):
                return answer
        started = real_now()
        answer = await trace_thefts(run, thefts)
        run.last_trace = (started, thefts, answer)
        return answer


async def trace_thefts(run: RunState, thefts: list[Row]) -> tuple[TraceResult, dict[str, tuple[Row, list[Row]]]]:
    transfers = [transfer_from_lookup(row) for row in await asyncio.gather(
        *[run.get(f"/transfers/{theft['transfer_ref']}") for theft in thefts])]
    freezes = holding_since(run.key)
    seen: dict[str, tuple[Row, list[Row]]] = {}
    innocent: set[str] = set()
    for _ in range(MAX_HOPS + 1):
        trace = trace_run(thefts, stop_at_innocent(transfers, innocent), freezes)
        new = {hop["to_account"] for hop in trace.hops} - seen.keys() - {None, CASH}
        if not new:
            break
        for account_id, found in zip(new, await asyncio.gather(*[look_up(run, a) for a in new])):
            seen[account_id] = found
            transfers += found[1]
        # A college is only recognised once its own account was read, so check everyone again.
        accounts = {account_id: account for account_id, (account, _) in seen.items()}
        for account_id, (account, rows) in seen.items():
            rows = add_receiver_details(rows, accounts)
            seen[account_id] = (account, rows)
            paid = [hop for hop in trace.hops if hop["to_account"] == account_id and hop["hop"] == 1]
            # Much money from several victims is not explained by steady trade, so follow it further.
            doubtful = len({hop["from_account"] for hop in paid}) > 1 and \
                sum(hop["stolen_amount"] for hop in paid) > SMALL_SHARE_OF_MONTH * average_month_in(account, rows)
            if innocent_check(account, rows)["proven"] and not doubtful:
                innocent.add(account_id)
        trace = trace_run(thefts, stop_at_innocent(transfers, innocent), freezes)
    save_trace(run.key, trace)
    return trace, seen


def save_trace(run_key: str, trace: TraceResult) -> None:
    """Replace the run's trace, so the pages always show one complete picture."""
    with db() as conn:
        conn.execute("DELETE FROM hops WHERE run_key = %s", [run_key])
        conn.execute("DELETE FROM stolen_parts WHERE run_key = %s", [run_key])
        for hop in trace.hops:
            conn.execute(
                "INSERT INTO hops (run_key, case_id, transfer_ref, from_account, from_bank, to_account, to_bank,"
                " amount, stolen_amount, at, hop) VALUES (%(run_key)s, %(case_id)s, %(transfer_ref)s,"
                " %(from_account)s, %(from_bank)s, %(to_account)s, %(to_bank)s, %(amount)s, %(stolen_amount)s,"
                " %(at)s, %(hop)s)", {**hop, "run_key": run_key})
            for bank in {hop["from_bank"], hop["to_bank"]} - {None, CASH}:
                conn.execute("INSERT INTO case_banks (run_key, case_id, bank, role) VALUES (%s, %s, %s, 'ON_PATH')"
                             " ON CONFLICT DO NOTHING", [run_key, hop["case_id"], bank])
        # A later look may show that the money never went to a bank. It loses access, unless we asked it for a freeze.
        conn.execute("DELETE FROM case_banks b WHERE run_key = %s AND role = 'ON_PATH' AND case_id = ANY(%s)"
                     " AND NOT EXISTS (SELECT 1 FROM hops h WHERE h.run_key = b.run_key AND h.case_id = b.case_id"
                     " AND b.bank IN (h.from_bank, h.to_bank))"
                     " AND NOT EXISTS (SELECT 1 FROM freezes f WHERE f.run_key = b.run_key AND f.case_id = b.case_id"
                     " AND f.bank = b.bank)"
                     " AND NOT EXISTS (SELECT 1 FROM steps s WHERE s.run_key = b.run_key AND s.case_id = b.case_id"
                     " AND s.bank = b.bank AND s.type = 'FREEZE_SENT')", [run_key, list({hop["case_id"] for hop in trace.hops})])
        for account_id, lots in trace.holdings.items():
            for lot in lots:
                conn.execute(
                    "INSERT INTO stolen_parts (run_key, account_id, case_id, theft_ref, amount, since)"
                    " VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (run_key, account_id, case_id, theft_ref)"
                    " DO UPDATE SET amount = stolen_parts.amount + excluded.amount",
                    [run_key, account_id, lot["case_id"], lot["theft_ref"], lot["amount"], lot["since"]])
