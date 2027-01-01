"""Follow stolen money from account to account. Pure functions, no network, no database.

Each account has a stolen part and an honest part. We only need to remember the stolen part:
when money leaves, the stolen part leaves first, oldest first, and the honest part stays.

    result = trace_run(thefts, transfers)
    result.holdings["ACCOUNT"]   # stolen money sitting there now
    result.hops                  # every step the stolen money took
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from app.fraud.score import MAX_HOPS
from app.types import Row

CASH = "CASH"


@dataclass
class TraceResult:
    # {account_id: [{"case_id", "theft_ref", "amount", "since"}]}, accounts with nothing left out
    holdings: dict[str, list[Row]] = field(default_factory=dict)
    # [{"case_id", "transfer_ref", "from_account", "from_bank", "to_account", "to_bank",
    #   "amount", "stolen_amount", "at", "hop"}]   hop 1 is the theft itself
    hops: list[Row] = field(default_factory=list)


def one_per_ref(transfers: list[Row]) -> list[Row]:
    """Keep one row per transfer. The same transfer shows up in both accounts' lists,
    and a limited bank leaves fields empty, so known values fill the gaps."""
    rows: dict[str, Row] = {}
    for transfer in transfers:
        known = {key: value for key, value in transfer.items() if value is not None}
        rows[transfer["ref"]] = {**transfer, **rows.get(transfer["ref"], {}), **known}
    return list(rows.values())


def trace_run(thefts: list[Row], transfers: list[Row], freezes: Sequence[Row] = ()) -> TraceResult:
    """Trace every theft of one run together, so shared accounts are counted once.

    thefts:    [{"case_id", "transfer_ref"}]
    transfers: [{"ref", "at" (datetime), "amount", "from_account", "from_bank", "to_account",
               "to_bank", "memo"}]. Any order, repeats allowed. to_account may be None when a
               bank that is not connected hides it: the money is then marked as gone from the
               first account, and the hop shows where the trail stops.
    freezes:   [{"account_id", "amount", "since" (datetime)}] that hold stolen money. Frozen money
               cannot leave, so what the account spends after that is its own money.
    """
    case_of: dict[str, str] = {}
    for theft in thefts:
        case_of.setdefault(theft["transfer_ref"], theft["case_id"])   # first case keeps it

    lots: Row = {}       # account -> stolen pieces, oldest first
    hops: list[Row] = []
    # At the same minute, the theft comes first.
    for transfer in sorted(one_per_ref(transfers),
                           key=lambda t: (t["at"], t["ref"] not in case_of, t["ref"])):
        source, target = transfer["from_account"], transfer["to_account"]
        here, left, moved = lots.get(source, []), transfer["amount"], []
        frozen = sum(f["amount"] for f in freezes if f["account_id"] == source and f["since"] <= transfer["at"])
        free = max(0, sum(lot["amount"] for lot in here) - frozen)
        while here and left and free:
            part = min(here[0]["amount"], left, free)
            free -= part
            moved.append({**here[0], "amount": part})
            left -= part
            here[0]["amount"] -= part
            if not here[0]["amount"]:
                here.pop(0)

        # Money that was already stolen keeps its first case. Only the rest is a new theft.
        if left and transfer["ref"] in case_of:
            moved.append({"case_id": case_of[transfer["ref"]], "theft_ref": transfer["ref"],
                          "amount": left, "hop": 0, "owner": source})

        rows: dict[str, Row] = {}       # one hop row per case, because one transfer can carry several cases
        for lot in moved:
            if lot["hop"] == MAX_HOPS:
                continue
            lot = {**lot, "hop": lot["hop"] + 1, "since": transfer["at"]}
            row = rows.setdefault(lot["case_id"], {
                "case_id": lot["case_id"], "transfer_ref": transfer["ref"], "stolen_amount": 0, "hop": lot["hop"],
                **{key: transfer[key] for key in ("from_account", "from_bank", "to_account", "to_bank",
                                                  "amount", "at")}})
            row["stolen_amount"] += lot["amount"]
            # Cash and hidden receivers hold nothing we can freeze. Money back at its owner is home.
            if target not in (None, CASH, lot["owner"]):
                lots.setdefault(target, []).append(lot)
        hops.extend(rows.values())

    holdings = {account: [{key: lot[key] for key in ("case_id", "theft_ref", "amount", "since")}
                          for lot in pieces]
                for account, pieces in lots.items() if pieces}
    return TraceResult(holdings, hops)
