"""Look accounts up and follow stolen money through the run. Lookups are free, so we always read fresh."""
import asyncio

from app.city.client import CityError
from app.fraud.facts import (
    add_receiver_details, stop_at_innocent, transfer_from_lookup, transfers_from_list)
from app.fraud.score import MAX_HOPS, innocent_check, match_claim
from app.fraud.trace import CASH, TraceResult, one_per_ref, trace_run
from app.worker.clock import city_now
from app.worker.database import all_rows, db
from app.worker.run_state import RunState


async def look_up(run: RunState, account_id: str) -> tuple[dict, list[dict]]:
    """The account and its transfers, with hidden receivers filled in where the city tells us."""
    account, listing = await asyncio.gather(
        run.get(f"/accounts/{account_id}"), run.get(f"/accounts/{account_id}/transfers"))
    rows = transfers_from_list(account, listing)
    hidden = [row["ref"] for row in rows if not row["from_account"] or not row["to_account"]]
    for ref in hidden:
        if ref not in run.transfers:  # a past transfer never changes, so one lookup is enough
            run.transfers[ref] = transfer_from_lookup(await run.get(f"/transfers/{ref}"))
    return account, one_per_ref(rows + [run.transfers[ref] for ref in hidden])


async def find_payment(run: RunState, claim: dict, accounts: list[str]) -> dict:
    """match_claim() over the caller's own accounts, and the payer's account if they name a transfer.

    Adds "payer" and "rows", the account the money left and its transfers."""
    found = {account_id: await look_up(run, account_id) for account_id in accounts}
    for ref in claim["transfer_ids"]:
        if not any(row["ref"] == ref for _, rows in found.values() for row in rows):
            try:
                payer = (await run.get(f"/transfers/{ref}"))["from_account"]
                found[payer] = await look_up(run, payer)
            except CityError as problem:
                if problem.status != 404:
                    raise
    rows = [row for _, rows in found.values() for row in rows]
    match = match_claim(claim, rows, city_now(run.row()))
    payer = next((row["from_account"] for row in rows if row["ref"] in match["refs"]), None)
    return {**match, "payer": found[payer][0] if payer else None, "rows": found[payer][1] if payer else []}


async def follow_money(run: RunState) -> tuple[TraceResult, dict[str, tuple[dict, list[dict]]]]:
    """Trace every theft of the run. Returns the trace and {account_id: (account, its transfers)}."""
    thefts = all_rows(
        "SELECT case_id, key AS transfer_ref FROM case_keys JOIN cases USING (run_key, case_id) WHERE run_key = %s"
        " AND key NOT LIKE 'account %%' AND (outcome IS NULL OR outcome NOT IN ('REJECTED', 'DUPLICATE'))", run.key)
    transfers = [transfer_from_lookup(row) for row in await asyncio.gather(
        *[run.get(f"/transfers/{theft['transfer_ref']}") for theft in thefts])]
    seen, innocent = {}, set()
    for _ in range(MAX_HOPS + 1):
        trace = trace_run(thefts, stop_at_innocent(transfers, innocent))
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
            if innocent_check(account, rows)["proven"]:
                innocent.add(account_id)
        trace = trace_run(thefts, stop_at_innocent(transfers, innocent))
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
        for account_id, lots in trace.holdings.items():
            for lot in lots:
                conn.execute(
                    "INSERT INTO stolen_parts (run_key, account_id, case_id, theft_ref, amount, since)"
                    " VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (run_key, account_id, case_id, theft_ref)"
                    " DO UPDATE SET amount = stolen_parts.amount + excluded.amount",
                    [run_key, account_id, lot["case_id"], lot["theft_ref"], lot["amount"], lot["since"]])
