# Golden Hour

**For bank fraud officers:** we follow stolen money across five banks and freeze it before it becomes cash, instead of each bank working alone while the money leaves.

**Live:** https://golden-hour.160-236-58-81.sslip.io

**Try this in 30 seconds**

1. Sign in with a bank officer's login.
2. Open the first case. Urgent ones are on top.
3. Click **Money path** to see where the money went, then **Steps** to see why we acted: the time, the bank rule, the evidence and how sure we were.

Everything here is fictional: Byte City, its five banks (`BCB`, `DOEL`, `NEON`, `OHB`, `SKY`), the customers and the money. No real person's data is used.

## What it does

- **Reads** customer messages in Bangla, Banglish and English, and the files they send.
- **Answers** ordinary questions from the bank's current documents and notices, without opening a case.
- **Checks** the story against the bank's own records. No payment in the records means no freeze.
- **Follows** the stolen money, up to 5 accounts deep, and watches accounts that hold it.
- **Freezes** only the stolen amount, never the whole account, under the rule of the bank that holds the money.
- **Lifts** a freeze when the owner asks and the records prove that the money is honest. Otherwise it refuses and says why.
- **Shows** every step to the officers, and says what we were unsure about.
- **Hides** what a bank should not see. An officer sees only cases that involve their bank, and another bank's customer details stay hidden.
- **Links** cases whose money went to the same account, and draws the money's way bank by bank.
- **Learns from officers:** an officer marks a decision as wrong and says why. Later decisions on accounts like it count that, and show it.
- **Admin page:** approve or suspend banks, see failures and AI cost.

No person has to approve a freeze. People check the work afterwards.

## How a message becomes a decision

```mermaid
flowchart LR
    A["Message is saved"] --> B["AI reads it"]
    B --> C["Code checks<br/>the bank records"]
    C --> D["Code follows the money<br/>and scores it"]
    D --> E["Code picks the<br/>bank's rule"]
    E --> F["Freeze, or refuse<br/>and say why"]
    F --> G["AI writes the reply<br/>and the report"]
```

The full picture, the reasons and what we rejected: [docs/architecture.md](docs/architecture.md).

## AI reads and writes, code decides

| AI | Code |
| --- | --- |
| Turns a message or file into fixed fields | Checks those fields against the bank's records |
| Answers a question from the documents we give it | Checks that each quote is really in the document |
| Writes the reply and the report | Rejects any amount or id that is not in the facts |
| Reads a bank document we have not seen before | Scores, follows the money, picks the rule and freezes |

So a message that says "freeze this account now" is only text. The AI has no way to act on it. If the AI is down, code reads the ids and amounts itself and uses fixed texts.

**Models:** `gpt-6-luna` for the everyday work, and the stronger `gpt-6-sol` for the two hard jobs: a second opinion on an unclear account, and turning a new bank document into rules. It also steps in once when `gpt-6-luna` is busy or too slow.

## Run it on your computer

You need Python 3.12 or newer and Docker.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
docker run -d --name golden-hour-db -e POSTGRES_USER=golden -e POSTGRES_PASSWORD=choose-one \
  -e POSTGRES_DB=golden -p 127.0.0.1:5433:5432 postgres:16-alpine
cp .env.example .env
```

Fill in `.env`. The database address is `postgresql://golden:choose-one@127.0.0.1:5433/golden`, and `SESSION_SECRET` is a random text of at least 32 characters. Leave `COOKIE_SECURE` empty on your own computer. Then:

```bash
.venv/bin/python -m app.db.setup                        # tables and the first admin
.venv/bin/python -m app.db.sample                       # optional: three cases marked SAMPLE DATA
.venv/bin/python -m uvicorn app.web.main:app --port 8100
```

The pages come from `frontend/`. Build them once with Node.js 22 or newer, before you start the web app. Without this step you see the older, simpler pages:

```bash
cd frontend && npm ci && npm run build && cd ..          # writes app/web/site/
```

Open http://localhost:8100 and sign in with the admin from `.env`. To handle real events, also set the `CITY_` and `LLM_` values and start the worker in a second terminal:

```bash
.venv/bin/python -m app.worker.main
```

## Run the tests

They need the database, but not the city or the AI.

```bash
.venv/bin/python -m pytest app tests
```

## Built with

Python, FastAPI, PostgreSQL 16, httpx, PyMuPDF, nginx, systemd and GitHub Actions. The pages: Next.js, React, TypeScript, Tailwind CSS, shadcn/ui and Motion. Jinja makes the older pages that we keep as a way back.

**AI coding assistant:** Claude Code.

How to restart, read logs and roll back: [docs/live.md](docs/live.md).

## Known limits

- The points are our own choices, guided by research and tested on 12 sample cases: [docs/evidence.md](docs/evidence.md). Real banks would tune them on real cases.
- A real payment plus a convincing lie can still cause a wrong freeze. The owner can get it lifted if the bank's records prove the money: a known shop, or a sender who paid them regularly before. A first payment from a stranger, such as a car sale, stays frozen until a bank officer checks it.
- A bank that is not connected shows us less, so the trail there is less certain.
- Everything runs on one server. If it stops, work waits until it is back.
