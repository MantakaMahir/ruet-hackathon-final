"""Choose the bank rule for a freeze, a confirm or a release.

Pure functions: no network, no files, no bank names in the logic.
A "rule card" is one section of a bank document in JSON (see data/rule_cards.json).

    choice = choose_rule(cards, documents, now, "NEON", "FREEZE", 30000, {"TRACE"})
    choice.basis, choice.missing_evidence, choice.channel, choice.shape, choice.requests
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone

from app.types import Row

CITY = "CITY"
TRUSTED_ISSUERS = {"BCB", "DOEL", "NEON", "OHB", "SKY", CITY}
CITY_TIME = timezone(timedelta(hours=6))

# Within one bank a circular wins over a manual. After that, the later date wins.
KIND_RANK = {"CIRCULAR": 2, "MANUAL": 1}

# Rough city minutes to get each kind of evidence. Used only to pick the faster rule.
# A police report is slow because most victims do not have one on the same night.
EVIDENCE_MINUTES = {"TRACE": 0, "ACCOUNT_CHECK": 0, "STATEMENT": 5, "APPROVAL": 8, "POLICE_REPORT": 15}

FREEZE_ACTIONS = ("FREEZE", "TEMPORARY_FREEZE")

# What a "MODIFIES" card may change in the rule it names.
CHANGEABLE = ("bands", "max_per_request", "over_max", "one_request_per_account",
              "duration_minutes", "renewable")


@dataclass
class RuleChoice:
    shape: str                  # ONE_REQUEST, SPLIT, APPROVAL_FIRST or NOT_ALLOWED
    reason: str                 # one plain sentence for the case page
    rule: Row | None = None           # the chosen card, with later changes applied
    basis: str | None = None           # document id to send as "basis"
    kind: str | None = None            # PERMANENT or TEMPORARY (what we hold afterwards)
    requests: list[int] = field(default_factory=list)          # amount of each request, in Taka
    needed_evidence: list[str] = field(default_factory=list)
    missing_evidence: list[str] = field(default_factory=list)
    channel: str | None = None         # value for "channel", or None to leave it out
    changed_by: list[str] = field(default_factory=list)        # documents that changed the rule
    conditions: list[str] = field(default_factory=list)        # checks the score or a person must do
    unsure_about: list[str] = field(default_factory=list)
    rejected: list[Row] = field(default_factory=list)          # [{"document", "section", "reason"}]

    @property
    def ready(self) -> bool:
        """True when the request can be sent now."""
        return self.shape in ("ONE_REQUEST", "SPLIT") and not self.missing_evidence


def choose_rule(cards: list[Row], documents: list[Row], now: datetime, bank: str, action: str, amount: int,
                evidence: Collection[str] = (), earlier_amounts: Sequence[int] = (),
                freeze_kind: str = "TEMPORARY") -> RuleChoice:
    """Pick one rule and say how to use it.

    cards            rule cards: the library, plus cards made from rule changes in this run
    documents        this run's documents: id, issuer, effective, replaces, withdrawn_at
    now              city time (datetime) at the moment of sending
    bank             the bank that HOLDS THE MONEY
    action           FREEZE (permanent or temporary, whichever works first),
                     TEMPORARY_FREEZE (also for a renewal), CONFIRM or RELEASE
    amount           whole Taka, the total we want on this account now
    evidence         names we already have, such as {"TRACE", "STATEMENT"}
    earlier_amounts  amounts already requested on this account in this case (not for a renewal)
    freeze_kind      only for CONFIRM: TEMPORARY, or PERMANENT when a rule change put it under review

    For a temporary freeze, choice.rule also has "duration_minutes" and "renewable".
    """
    if amount <= 0:
        return RuleChoice("NOT_ALLOWED", "The amount must be at least 1 Taka.")
    if now.tzinfo:
        now = now.astimezone(CITY_TIME)
    today = now.date().isoformat()
    docs = {doc["id"]: doc for doc in documents}

    # 1. Keep the cards in force for this bank. Write down why the others are out.
    valid, rejected = [], []
    for card in cards:
        issuer = docs.get(card["source_id"], card)["issuer"]
        if issuer in TRUSTED_ISSUERS and issuer not in (bank, CITY):
            continue  # a rule of another bank says nothing about this account
        problem = card_problem(card, cards, docs, today)
        if not problem:
            valid.append(card)
        elif is_about(card, action):
            reject(rejected, card, problem)

    # 2. Apply circulars that change a rule, then fit each rule to the amount.
    plans: list[Row] = []
    for card in rules_for(action, freeze_kind, valid):
        rule, changed_by = apply_changes(card, valid, docs, now)
        plan = plan_amount(rule, amount, set(evidence), earlier_amounts, action)
        if plan is None:
            reject(rejected, card, f"It says nothing about a request of {amount:,} Tk")
        else:
            plans.append({**plan, "card": card, "rule": rule, "changed_by": changed_by})

    # 3. If two documents give a rule for the same action, only the stronger one counts.
    best, unsure = [], []
    for name in dict.fromkeys(plan["card"]["action"] for plan in plans):
        same = [plan for plan in plans if plan["card"]["action"] == name]
        winner = max(same, key=lambda plan: strength(plan["card"], docs))
        best.append(winner)
        for plan in same:
            if plan is not winner:
                explain_loss(plan["card"], winner["card"], docs, rejected, unsure)

    # 4. Permanent or temporary? Take the one we can send first. If equal, permanent.
    best.sort(key=lambda plan: (plan["shape"] == "NOT_ALLOWED", minutes_to_wait(plan["missing"]),
                                plan["card"]["action"] == "TEMPORARY_FREEZE"))
    for plan in best[1:]:
        missing = ", ".join(plan["missing"])
        reject(rejected, plan["card"], plan["problem"] or
               (f"It would also work, but still needs {missing}" if missing else
                "It would also work, but the chosen rule is better: permanent before temporary"))

    used = best[0]["changed_by"] if best else []
    for card in valid:
        of_bank = docs[card["source_id"]]["issuer"] == bank
        if of_bank and is_about(card, action) and card["effect"] != "ALLOWS" and card["source_id"] not in used:
            reject(rejected, card, no_permission_reason(card))

    if not best:
        return RuleChoice("NOT_ALLOWED", f"No document in force at {bank} allows this.", rejected=rejected)
    return build_choice(best[0], action, now, unsure, rejected)


# --- Is this card in force? ---------------------------------------------------------------

def card_problem(card: Row, cards: list[Row], docs: dict[str, Row], today: str) -> str | None:
    """Why this card can't be used today, or None if it can."""
    problem = document_problem(docs.get(card["source_id"]), today)
    if problem:
        return problem
    if card["valid_until"] and card["valid_until"] < today:
        return f"It ended on {card['valid_until']}"
    newer = replaced_by(card, cards, docs, today)
    if newer:
        return f"Replaced by {newer}"
    basis = card["basis_to_cite"]
    if card["effect"] == "ALLOWS" and basis and basis != card["source_id"]:
        if document_problem(docs.get(basis), today):
            return f"It tells us to cite {basis}, which is not in force"
    return None


def document_problem(doc: Row | None, today: str) -> str | None:
    if doc is None:
        return "It is not in this run's document list"
    if doc["issuer"] not in TRUSTED_ISSUERS:
        return f"Its issuer, {doc['issuer']}, may not make bank rules"
    if doc.get("withdrawn_at"):
        return "The bank withdrew it"
    if doc["effective"] > today:
        return f"Not in force until {doc['effective']}"
    return None


def replaced_by(card: Row, cards: list[Row], docs: dict[str, Row], today: str) -> str | None:
    """Id of the document that replaced this section, or None.

    A replacement stays even if the newer document is withdrawn later: the old text never comes back.
    """
    old = docs[card["source_id"]]

    def took_over(doc: Row | None) -> bool:
        return bool(doc) and doc["id"] != old["id"] and doc["issuer"] == old["issuer"] and doc["effective"] <= today

    for doc in docs.values():  # the whole document, from the city's own data
        if doc.get("replaces") == old["id"] and took_over(doc):
            return doc["id"]
    for other in cards:  # one section, found only in the text
        if other["valid_until"] and other["valid_until"] < today:
            continue
        for target in other["replaces"]:
            if (target["document"] == old["id"] and covers_section(target["section"], card["section"])
                    and took_over(docs.get(other["source_id"]))):
                return other["source_id"]
    return None


def covers_section(target: str | None, section: str) -> bool:
    """Section 1 covers 1 and 1.2. None covers the whole document. Bangla digits count too."""
    if target is None:
        return True
    target, section = (str(s).translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")) for s in (target, section))
    return section == target or section.startswith(target + ".")


# --- Which cards answer this action? --------------------------------------------------------

def is_about(card: Row, action: str) -> bool:
    if action == "FREEZE":
        return card["action"] in (None, *FREEZE_ACTIONS)
    if action == "CONFIRM":
        return card["action"] in (None, "CONFIRM", "FREEZE")
    return card["action"] in (None, action)


def rules_for(action: str, freeze_kind: str, valid: list[Row]) -> list[Row]:
    allows = [card for card in valid if card["effect"] == "ALLOWS"]
    if action == "FREEZE":
        return [card for card in allows if card["action"] in FREEZE_ACTIONS]
    if action != "CONFIRM":
        return [card for card in allows if card["action"] == action]

    confirms = [card for card in allows if card["action"] == "CONFIRM"]
    if freeze_kind == "PERMANENT":
        # A confirm rule next to a temporary freeze rule is only for temporary freezes.
        temporary = {card["source_id"] for card in allows if card["action"] == "TEMPORARY_FREEZE"}
        confirms = [card for card in confirms if card["source_id"] not in temporary]
    # No confirm rule: after a rule change, the freeze must meet the new freeze rule.
    return confirms or [card for card in allows if card["action"] == "FREEZE"]


def apply_changes(card: Row, valid: list[Row], docs: dict[str, Row], now: datetime) -> tuple[Row, list[str]]:
    """Return a copy of the card with later changes in it, and the documents that changed it."""
    rule = {**card, "conditions": list(card["conditions"]), "basis_to_cite": card["basis_to_cite"] or card["source_id"]}
    changed_by: list[str] = []
    is_freeze = card["action"] in FREEZE_ACTIONS
    for change in sorted(valid, key=lambda c: strength(c, docs)):  # the strongest is applied last
        if change["effect"] != "MODIFIES":
            continue
        if change["action"] not in (None, card["action"]) and not (change["action"] == "FREEZE" and is_freeze):
            continue
        target = change["modifies"]
        if target["field"] == "channel":
            # The desk that is open at night is the same for every freeze rule of the bank,
            # so this still counts when a new manual replaces the one it names.
            if is_freeze:
                rule["channel"] = change["channel"]
                if change["channel"] and in_window(now.time(), change["channel"]):
                    changed_by.append(change["source_id"])
            continue
        city_wide = docs[change["source_id"]]["issuer"] == CITY and target["document"] is None
        # An old rule that goes on under a new document's id is still the rule that this document changes.
        if not city_wide and not (target["document"] in (card["source_id"], card.get("carried_from"))
                                  and covers_section(target["section"], card["section"])):
            continue
        if target["field"] == "evidence" and len(change["bands"]) == 1:
            # "Every freeze now needs X": the old amount ranges stay, and each of them needs X too.
            rule["bands"] = [{**band, "evidence": list(dict.fromkeys(band["evidence"] + change["bands"][0]["evidence"]))}
                             for band in rule["bands"]]
            change = {**change, "bands": []}
        for name in CHANGEABLE:
            if change[name] or target["field"] == name:
                rule[name] = change[name]
        rule["conditions"] += change["conditions"]
        if change["basis_to_cite"] == change["source_id"]:
            rule["basis_to_cite"] = change["source_id"]
        changed_by.append(change["source_id"])
    return rule, list(dict.fromkeys(changed_by))


def in_window(time: time, channel: dict[str, str]) -> bool:
    """Is this time inside the channel's hours? The window may cross midnight (23:30 to 06:00)."""
    start, end, clock = channel.get("from"), channel.get("to"), time.strftime("%H:%M")
    if not start or not end:
        return True
    if start <= end:
        return start <= clock < end
    return clock >= start or clock < end


# --- Amount and evidence ----------------------------------------------------------------------

def plan_amount(rule: Row, amount: int, evidence: set[str], earlier_amounts: Sequence[int], action: str) -> Row | None:
    """How to ask for this amount under this rule. None if the rule does not cover the amount."""
    limit, over_max = rule["max_per_request"], rule["over_max"]
    over = limit is not None and amount > limit
    plan = {"shape": "ONE_REQUEST", "requests": [amount], "needed": [], "missing": [], "problem": None, "unsure": []}

    if rule["one_request_per_account"] and earlier_amounts:
        return {**plan, "shape": "NOT_ALLOWED", "requests": [],
                "problem": "The bank takes one request per account in a case, and one was already sent"}
    if over and over_max == "REFUSED":
        return {**plan, "shape": "NOT_ALLOWED", "requests": [],
                "problem": f"The bank refuses more than {limit:,} Tk"}
    if over and over_max not in ("SPLIT", "ESCALATE"):
        return None

    # Earlier requests count too, so that two small ones can't avoid the evidence for a large one.
    band = find_band(rule["bands"], amount + sum(earlier_amounts))
    if band is None and over_max in ("SPLIT", "ESCALATE"):
        band = find_band(rule["bands"], min(amount, limit or amount))
    if band is None:
        return None

    if over and over_max == "SPLIT":
        if action == "CONFIRM":  # the freeze already exists, so it can't be split
            plan["unsure"].append(f"The freeze is above {limit:,} Tk, the limit for one request")
        else:
            plan["shape"] = "SPLIT"
            plan["requests"] = split_amount(amount, rule["max_per_request"])

    plan["needed"] = list(band["evidence"])
    if (band["approval"] or (over and over_max == "ESCALATE")) and "APPROVAL" not in plan["needed"]:
        plan["needed"].append("APPROVAL")
    plan["missing"] = [name for name in plan["needed"] if name not in evidence]
    if "APPROVAL" in plan["missing"]:
        plan["shape"] = "APPROVAL_FIRST"
    return plan


def find_band(bands: list[Row], amount: int) -> Row | None:
    """"above" is not included, "up_to" is included."""
    for band in bands:
        if amount > band["above"] and (band["up_to"] is None or amount <= band["up_to"]):
            return band
    return None


def split_amount(amount: int, limit: int) -> list[int]:
    parts = [limit] * (amount // limit)
    return parts + [amount % limit] if amount % limit else parts


def minutes_to_wait(missing: list[str]) -> int:
    return max((EVIDENCE_MINUTES.get(name, 99) for name in missing), default=0)


# --- Order and explanations -------------------------------------------------------------------

def strength(card: Row, docs: dict[str, Row]) -> tuple[int, str]:
    return KIND_RANK.get(card["doc_kind"], 0), docs[card["source_id"]]["effective"]


def explain_loss(loser: Row, winner: Row, docs: dict[str, Row], rejected: list[Row], unsure: list[str]) -> None:
    (loser_kind, loser_date), (winner_kind, winner_date) = strength(loser, docs), strength(winner, docs)
    if winner_kind > loser_kind:
        reject(rejected, loser, f"{winner['source_id']} wins: a circular wins over a manual")
        if loser_date > winner_date:
            unsure.append(f"{loser['source_id']} is newer than {winner['source_id']}, but a circular wins over a manual")
    elif winner_date > loser_date:
        reject(rejected, loser, f"{winner['source_id']} wins: it took effect later")
    else:
        reject(rejected, loser, f"{winner['source_id']} section {winner['section']} was taken first, with equal rank")
        unsure.append(f"{loser['source_id']} and {winner['source_id']} have equal rank")


def no_permission_reason(card: Row) -> str:
    if card["effect"] == "INFORMS":
        return "It only gives information and allows nothing"
    return f"It only changes the {card['modifies']['field']} of another rule. It does not apply here and allows nothing by itself"


def reject(rejected: list[Row], card: Row, reason: str) -> None:
    rejected.append({"document": card["source_id"], "section": card["section"], "reason": reason})


def build_choice(plan: Row, action: str, now: datetime, unsure: list[str], rejected: list[Row]) -> RuleChoice:
    rule = plan["rule"]
    channel = None
    if action in FREEZE_ACTIONS and rule["channel"] and in_window(now.time(), rule["channel"]):
        channel = rule["channel"]["value"]
    kind = None
    if action != "RELEASE":
        kind = "TEMPORARY" if rule["action"] == "TEMPORARY_FREEZE" else "PERMANENT"

    name = f"{rule['source_id']} section {rule['section']}"
    if plan["problem"]:
        reason = f"{name} applies. {plan['problem']}."
    elif plan["missing"]:
        reason = f"{name} applies. Still needed: {', '.join(plan['missing'])}."
    else:
        reason = f"{name} allows this, and we have everything it asks for."
    return RuleChoice(shape=plan["shape"], reason=reason, rule=rule, basis=rule["basis_to_cite"], kind=kind,
                      requests=plan["requests"], needed_evidence=plan["needed"], missing_evidence=plan["missing"],
                      channel=channel, changed_by=plan["changed_by"], conditions=rule["conditions"],
                      unsure_about=plan["unsure"] + unsure, rejected=rejected)


# --- Rule changes ---------------------------------------------------------------------------------

def apply_rule_change(documents: list[Row], event: Row) -> list[Row]:
    """This run's documents after a RULE_CHANGE event. The list passed in is not changed.

    The new document also needs a rule card. Add it to the cards of this run only.
    """
    new = event["document"]
    after = [{**doc, "withdrawn_at": event["at"]} if doc["id"] == event["withdrawn"] else doc
             for doc in documents if doc["id"] != new["id"]]
    return after + [{**new, "withdrawn_at": None}]
