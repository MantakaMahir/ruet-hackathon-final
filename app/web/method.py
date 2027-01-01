"""The page "How we decide": each sign with its points and where the idea comes from.

The points are read from app/fraud/score.py, so this page always shows what the code really does.
"""
from app.fraud import score

SOURCES = {
    1: ("Design Patterns for Securing LLM Agents, 2025", "https://arxiv.org/abs/2506.08837"),
    2: ("Script Shift: attacks in Bangla and Banglish, 2026", "https://zenodo.org/records/23878541"),
    3: ("RUSI, Following the Fraud: real mule accounts at one UK bank, 2025",
        "https://static.rusi.org/following-the-fraud-the-role-of-money-mules.pdf"),
    4: ("FlowScope: following laundered money, AAAI 2020",
        "https://cdn.aaai.org/ojs/5906/5906-13-9131-1-10-20200513.pdf"),
    5: ("Bitcoin Redux: tracing stolen coins, 2018",
        "https://www.pure.ed.ac.uk/ws/files/251179449/Bitcoin_Redux_ANDERSON_DOA31032018_VOR.pdf"),
}

THEFT = [  # points, sign, why
    (score.CLAIM_MATCHES, "The bank's records show the payment", "A story without a payment proves nothing"),
    (score.STOLEN_STORY, "The caller describes a theft or a trick", "A wrong number or late goods is not theft"),
    (score.FIRST_PAYMENT, "First payment to this receiver", "People know their family, landlord and shops"),
    (score.UNUSUAL_AMOUNT, "Bigger than the sender normally pays", "It does not fit the customer's habits"),
    (score.OTHER_VICTIM, "Another person reports the same receiver", "Two separate people tell the same story"),
    (score.RECORDS_DISAGREE, "The claim or a file does not fit the records", "We trust the bank's records more than a claim"),
    (score.GOODS_QUARREL, "A quarrel about goods", "The shop has to solve a late delivery. We do not freeze for it"),
]
ACCOUNT = [  # points, sign, why, source number or None for our own choice
    (score.FIRST_RECEIVER, "The stolen money went straight here", "Shown by the bank's own records", None),
    (score.MOSTLY_STOLEN, "Half or more of its new money is stolen", "Shown by the bank's own records", None),
    (score.SENT_ON_FAST, "Sent most of it on within 10 minutes", "28% of the money left real mule accounts within 15 minutes", 3),
    (score.SENT_ON_IN_AN_HOUR, "Sent most of it on within an hour", "Another 25% left within the hour", 3),
    (score.EMPTIED, "Emptied, or turned into cash", "Middle accounts pass money on and keep little", 4),
    (score.NEW_ACCOUNT, "New, or almost never used", "Few points, because about 60% of mule accounts were over a year old", 3),
    (score.MANY_ACCOUNTS, "Many strangers pay in, or money is split", "A person's account rarely does this", None),
    (score.PAID_BY_SUSPECT, "Paid by an account that already looks bad", "Shown by the bank's own records", None),
    (score.OTHER_CONFIRMED_CASE, "Part of another confirmed theft tonight", "Thieves use the same account again", None),
    (score.NO_INNOCENT_RECORD, "No record explains the money", "We look for an innocent reason first", None),
    (score.OFFICER_SIGN, "An officer of this bank said such an account should have been frozen",
     "People correct us. It counts only next to a sign in the records", None),
    (score.SHOP_LIKE, "Long, steady trade", "Hard to fake", None),
    (score.SMALL_SHARE, "Tiny next to its normal income", "Likely an honest shop or person", None),
]
DESIGN = [  # choice, what the research found, source number
    ("AI reads and writes. Only code can freeze money",
     "After an AI reads a stranger's text, that text must not be able to trigger an action", 1),
    ("We test attacks in Bangla and Banglish too", "Hidden orders worked in 45.4% of English tests and 7.9% of Bangla ones", 2),
    ("Each stolen Taka is followed once, and not spread by percentage",
     "For one theft, sharing by percentage marked 93% of all addresses. First in, first out marked 1.35%", 5),
]
# Measured on 1 January 2027: tests/try_bars.py, and the live problems test-1 to test-7.
BARS = [("50 to 60", "11 of 12", "Not measured"), (str(score.FREEZE_BAR), "12 of 12", "402,000 Tk"),
        ("70 to 80", "11 of 12", "165,000 Tk")]
