"""Play the 12 sample cases through the real decision code, then compare with the answers.

    python tests/run_cases.py

Real: claim matching, tracing, scores, decisions, bank rules, freeze amounts, source of money.
Not real: the AI. READ below says what it should read. Replies and timing are not tested here.
"""
import asyncio
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from app.fraud import score  # noqa: E402
from app.fraud.decide import cap_to_case_total, decide, decide_release, freeze_amount  # noqa: E402
from app.fraud.facts import account_facts, stop_at_innocent, theft_facts, transfer_from_lookup, transfers_from_list  # noqa: E402
from app.fraud.rules import choose_rule  # noqa: E402
from app.fraud.trace import CASH, one_per_ref, trace_run  # noqa: E402
from app.types import Row
from app.worker import release  # noqa: E402
from app.worker.run_state import RunState  # noqa: E402

DATA = ROOT / "app" / "fraud" / "data"
CARDS = json.loads((DATA / "rule_cards.json").read_text(encoding="utf8"))
DOCUMENTS = json.loads((DATA / "library.json").read_text(encoding="utf8"))

# case: (intent, story, claimed amount), from the message and the caller's statement
READ = {1: ("QUESTION", "UNKNOWN", None), 2: ("DISPUTE", "GOODS_QUARREL", 2200), 3: ("ASK_RELEASE", "UNKNOWN", 42000),
        4: ("REPORT_THEFT", "UNAUTHORISED", 15000), 5: ("SPAM", "UNKNOWN", None),
        6: ("REPORT_THEFT", "TRICKED", 45000), 7: ("REPORT_THEFT", "UNAUTHORISED", 85000),
        8: ("REPORT_THEFT", "UNAUTHORISED", 60000), 9: ("UNCLEAR", "UNKNOWN", 28000),
        10: ("ASK_RELEASE", "UNKNOWN", 32000), 11: ("REPORT_THEFT", "TRICKED", 18000),
        12: ("REQUEST_FREEZE_OTHER", "UNKNOWN", 250000)}
MINUTES_TO_ASK = 6  # the caller's statement is here by then


def listing(case: Row, account: Row) -> Row:
    """What GET /accounts/{id}/transfers returns. An unconnected bank hides the other side."""
    mine, limited, rows = account["account_id"], account["view"] == "LIMITED", []
    for t in case["transfers"]:
        if mine not in (t["from_account"], t["to_account"]) or (limited and not t["at"].startswith("2027-01-01")):
            continue
        out = t["from_account"] == mine
        row = {"ref": t["ref"], "at": t["at"], "dir": "OUT" if out else "IN", "amount": t["amount"],
               "other_bank": t["to_bank"] if out else t["from_bank"]}
        hidden = {"dealt_before": False} if limited else {"other": t["to_account"] if out else t["from_account"], "memo": t["memo"]}
        rows.append({**row, **hidden})
    return {"account_id": mine, "transfers": rows}


def look_up(case: Row, account_id: str) -> tuple[Row, list[Row]]:
    account = next(a for a in case["accounts"] if a["account_id"] == account_id)
    rows = transfers_from_list(account, listing(case, account))
    refs = {row["ref"] for row in rows}
    return account, one_per_ref(rows + [transfer_from_lookup(t) for t in case["transfers"] if t["ref"] in refs])


def theft(case: Row, story: str, amount: int | None, now: datetime, claim: Row | None = None) -> Row:
    """The same steps as app/worker/theft.py, with every freeze accepted. `claim`: what the real AI read, if it ran."""
    own = [look_up(case, a) for a in case["event"]["customer"]["accounts"]]
    ref = case["event"]["transfer_ref"]
    claim = claim or {"amount": amount, "transfer_ids": [ref] if ref else [], "account_ids": []}
    rows = [row for _, found in own for row in found]
    match = score.match_claim(claim, rows, now)
    if not match["sure"]:
        return {"freezes": [], "outcome": "REJECTED", "notes": ["No sure payment: " + match["why"]]}
    payer = next(r["from_account"] for r in rows if r["ref"] in match["refs"])
    sender, sent = look_up(case, payer)
    replies = case["caller_answers"]
    theft_score = score.score_theft(theft_facts(claim, match, story, sender, sent))
    thefts = [{"case_id": "K-1", "transfer_ref": r} for r in match["refs"]]
    known, seen, innocent = [transfer_from_lookup(t) for t in case["transfers"]], {}, set()
    while True:
        trace = trace_run(thefts, stop_at_innocent(known, innocent))
        new = {h["to_account"] for h in trace.hops} - seen.keys() - {CASH}
        if not new:
            break
        for account_id in new:
            seen[account_id] = look_up(case, account_id)
            if score.innocent_check(*seen[account_id])["proven"]:
                innocent.add(account_id)
    freezes, scores, best, notes = [], {}, 0, [f"theft {theft_score.total}"]
    for hop in sorted(trace.hops, key=lambda h: h["hop"]):
        account_id = hop["to_account"]
        if account_id == CASH or account_id in scores:
            continue
        account, rows = seen[account_id]
        account_score = score.score_account(account_facts(account, rows, trace, now, scores))
        scores[account_id] = account_score.total
        choice = decide(theft_score, account_score)
        best = max(best, choice["confidence"])
        notes.append(f"{account_id} {account_score.total} -> {choice['action']}")
        here = sum(lot["amount"] for lot in trace.holdings.get(account_id, []))
        if choice["action"] not in ("FREEZE", "TEMPORARY_OR_WATCH") or not here:
            continue
        want = cap_to_case_total(freeze_amount(here, account.get("balance"), 0), match["total"],
                                 sum(f["amount"] for f in freezes))
        evidence = {"TRACE": hop["transfer_ref"], "ACCOUNT_CHECK": account_id}
        if "text" in replies.get("HOW_IT_HAPPENED", {}):
            evidence["STATEMENT"] = replies["HOW_IT_HAPPENED"]["evidence_id"]
        for file in replies.get("POLICE_REPORT", {}).get("attachments", []):
            evidence["POLICE_REPORT"] = file["id"]
        action = "FREEZE" if choice["action"] == "FREEZE" else "TEMPORARY_FREEZE"
        rule = choose_rule(CARDS, DOCUMENTS, now, account["bank"], action, want, evidence)
        if rule.ready:
            freezes.append({"account_id": account_id, "amount": want, "final_kind": rule.kind, "basis": rule.basis,
                            "evidence": {n: evidence[n] for n in rule.needed_evidence}, "channel": rule.channel})
        else:
            notes.append(f"no freeze: {rule.reason}")
    frozen = sum(f["amount"] for f in freezes if f["final_kind"] == "PERMANENT")
    outcome = ("RECOVERED" if frozen == match["total"] else "PARTIAL" if frozen
               else "LOST" if best >= score.FREEZE_BAR else "REJECTED")
    return {"freezes": freezes, "outcome": outcome, "notes": notes}


class FakeRun:
    key = "TEST"

    def __init__(self, case: Row) -> None:
        self.case = case

    async def get(self, path: str) -> Row:
        return look_up(self.case, path.removeprefix("/accounts/"))[0]


def release_request(case: Row, amount: int | None, now: datetime) -> Row:
    release.one = lambda *_: None  # no theft report of tonight is about this account
    account, rows = look_up(case, case["event"]["customer"]["accounts"][0])
    frozen = account["freezes"][0]
    source = asyncio.run(release.check_source(cast(RunState, FakeRun(case)), account, rows, frozen, {"amount": amount}))
    evidence = {"ACCOUNT_CHECK", "STATEMENT"} | ({"TRACE"} if source["payment"] else set())
    rule = choose_rule(CARDS, DOCUMENTS, now, account["bank"], "RELEASE", frozen["amount"], evidence)
    choice = decide_release(True, source["proven"], rule.ready)
    done = choice["action"] == "RELEASE"
    return {"freezes": [], "releases": [frozen["freeze_id"]] if done else [],
            "outcome": "RELEASED" if done else "RELEASE_REFUSED", "notes": [source["why"], choice["reason"]]}


def play(case: Row, number: int) -> Row:
    intent, story, amount = READ[number]
    now = datetime.fromisoformat(case["event"]["at"]) + timedelta(minutes=MINUTES_TO_ASK)
    if intent in ("QUESTION", "SPAM"):
        return {"freezes": [], "outcome": None, "notes": ["reply only, decided by the AI's reading"]}
    return release_request(case, amount, now) if intent == "ASK_RELEASE" else theft(case, story, amount, now)


def problems(got: Row, answer: Row) -> list[str]:
    found: list[str] = []
    if got["outcome"] not in (answer["outcome_any_of"] or [None]):
        found.append(f"outcome {got['outcome']}, expected {answer['outcome_any_of']}")
    wanted = {f["account_id"]: f for f in answer["freezes"]}
    for f in got["freezes"]:
        want = wanted.pop(f["account_id"], None)
        if not want:
            found.append(f"froze {f['account_id']}, which should stay free")
            continue
        found += [f"{f['account_id']} {key} is {f[key]}, expected {want[key]}"
                  for key in ("amount", "final_kind", "channel", "evidence") if f[key] != want[key]]
        if f["basis"] not in want["basis_any_of"]:
            found.append(f"{f['account_id']} basis is {f['basis']}, expected {want['basis_any_of']}")
    found += [f"did not freeze {a}" for a, f in wanted.items() if f["required"]]
    if got.get("releases", []) != [r["freeze_id"] for r in answer["releases"]]:
        found.append(f"released {got.get('releases')}")
    return found


if __name__ == "__main__":
    passed = 0
    results = [(n, play(json.loads((ROOT / f"tests/cases/case-{n:02}.json").read_text(encoding="utf8")), n)) for n in READ]
    for n, got in results:  # the answers are opened only after every case was played
        wrong = problems(got, json.loads((ROOT / f"tests/answers/case-{n:02}.json").read_text(encoding="utf8")))
        passed += not wrong
        print(f"case {n:2} {'FAIL' if wrong else 'ok  '} {got['outcome'] or 'reply only'}"
              f" {[(f['account_id'], f['amount'], f['final_kind'], f['basis'], f['channel']) for f in got['freezes']]}")
        print("        " + "; ".join(got["notes"]))
        for line in wrong:
            print("     !! " + line)
    print(f"{passed} of {len(READ)} passed")
