# Architecture: Golden Hour

**In one sentence:** the city's messages are saved first, a worker follows the money and freezes it by the bank's own rules, and officers see every step afterwards.

**The main idea: AI reads and writes. Code decides and acts.** A customer's words can never make the AI freeze money, because the AI has no way to act.

Solid boxes are in the code today. Dashed boxes are planned and not built yet.

## 1. The whole system

```mermaid
flowchart LR
    City["Byte City<br/>5 banks, customers"]
    People["Bank officers<br/>and our admin"]
    AI["AI models<br/>cheap and strong"]

    subgraph VPS["Our server"]
        Web["Web app<br/>receives events, checks who may<br/>see what, sends pages and data"]
        DB[("PostgreSQL<br/>events, jobs, cases,<br/>steps, costs")]
        Worker["Worker<br/>does all the case work"]
        Fraud["Fraud code<br/>trace, score, amount, rule"]
    end

    City -- "1. event" --> Web
    Web -- "2. save, then answer 200" --> DB
    DB -- "3. next job" --> Worker
    Worker -- "4. read or write text" --> AI
    Worker -- "5. ask for a decision" --> Fraud
    Worker -- "6. look up, ask, freeze, close" --> City
    Worker -- "7. save each step" --> DB
    DB -- "only what this bank may see" --> Web
    Web -- "pages without data, then<br/>this bank's data as JSON" --> Browser["Browser<br/>React pages, ask again every 4 seconds"]
    Browser <--> People
```

The web app and the worker are two separate programs. They share only the database, so if one stops, the other keeps running.

## 2. One theft, from message to close

```mermaid
flowchart TD
    M["Message arrives and is saved"] --> R["AI reads it into fixed fields"]
    R -- "question or spam" --> A["Reply, no case"]
    R -- "please unfreeze" --> Y["Prove who asks and where the money<br/>came from. Release it, or refuse and say why"]
    R -- "anything else" --> C["Open a case, or join the one<br/>about the same theft"]
    C --> S["Ask the caller how it happened"]
    S --> G{"Is the payment in<br/>the bank's records?"}
    G -- "no" --> Q["Ask which payment it was.<br/>No freeze without it"]
    Q --> G
    G -- "yes" --> T["Follow the money,<br/>up to 5 accounts deep"]
    T --> P["Two scores: was it stolen?<br/>Is this account part of it?"]
    P -- "under 50" --> N["No freeze. Record why"]
    P -- "50 to 64" --> F1["Temporary freeze,<br/>if the bank allows it"]
    P -- "65 or more" --> F2["Freeze"]
    F1 --> L["Use the rule of the bank<br/>that holds the money"]
    F2 --> L
    L --> E["Send the document, the evidence<br/>and only the stolen amount"]
    E --> K["Confirm if it was temporary"]
    K --> X["Close: outcome, message to the caller,<br/>report to the bank"]
    N --> X

    W["Watched account moves money"] --> T
    V["Strong AI gives a second opinion,<br/>only for a score of 30 to 64"] --> P
    U["Bank changes a rule"] --> K
    Y --> X
```

Every new event only wakes the case. The worker then looks at the whole case again from its records and does what is possible now. So late events, or a restart in the middle, do not confuse it.

## 3. Why we built it this way

| We chose | We rejected | Why | The price we pay |
| --- | --- | --- | --- |
| Code decides, AI only reads and writes | One AI that decides everything | From the same facts, code always decides the same, and a message cannot talk it into a freeze. The AI can still misread a message, so unclear stories stop at 64. For an unclear account, an AI review may move the result by 10 points, but never up to a permanent freeze | Points judge unusual stories less well |
| Save the event, work later | Do the work before answering | The city waits only 5 seconds, and AI can be slower | We need a separate worker |
| Jobs in PostgreSQL | A separate queue, or memory | They survive a restart, with nothing extra to run | The worker checks for jobs 5 times a second |
| One worker, many cases at once | Several workers | Two workers could freeze the same money twice | One worker is the limit on how much we can handle |
| Bank rules as data, each with its source sentence | Rules written in code | A new document needs no new code, and every freeze can show its rule | One wrong rule card causes many refusals, so a person must check them |
| Stolen money leaves an account first | Share it out by percentage | An honest balance stays untouched | It is a choice, not a proven fact |
| React pages (Next.js, shadcn/ui), built into plain files before a deployment and sent by the same web app | Pages made on the server (our first version), or Next.js as a second program on the server | Smoother live pages and forms that keep what an officer types, still with one program and one address. The old page functions still check every request, so hidden data never reaches the browser | A build step in every deployment, two languages in the code, and no page without JavaScript |

## 4. When something goes wrong

| Problem | What happens |
| --- | --- |
| The same event comes twice | The run and event number are unique, so the second copy is ignored |
| A bank is down | The request did not happen, so we send it again after 3 seconds |
| The city says that we ask too fast (429) | We send at most 8 requests in 1.1 seconds for each run, so this should be rare. We try 4 times in all: a lookup waits 1, 2 and then 3 seconds, and everything else waits 1 second each time. If the city still says no, lookups and closing a case are tried again later, and a freeze is asked for again at the next look at the case. A reply to a customer, or another action such as confirming a freeze, is marked as failed and is not sent again |
| A bank does not answer | It may have worked. We look in the city's case file first, and only then send it again with the same key |
| The AI is down or gives a bad answer | It gets 20 seconds and one retry. Then code finds ids and amounts itself and uses fixed texts. If both tries hang, we leave the AI alone for a minute |
| The worker restarts | Unfinished jobs start again, and a half-sent request counts as unknown |
| We missed events | Every 20 seconds we ask the city for its full list and save what is new |
| The city uses `R-1` again | A new bank token means a new run with our own id, so records never mix |
| A new version is broken | The deploy script checks it, and goes back to the last version |

## 5. What each bank sees

A bank sees a case only if its customer was robbed, or the money passed through it.

- **The customer's bank** sees the message, the reasons and the evidence of its own steps.
- **Another bank on the path** sees the amount, its own accounts, the freeze and a short reason. It does not see the customer's message or the reports.
- **A bank that is waiting or suspended** sees nothing.

**Why:** the other bank needs enough to trust the freeze, not a stranger's private life. The server applies this when it reads the data (`app/web/page_data.py`), not in the page. The JSON answers (`app/web/api.py`) send only fields that the page shows.

## 6. Security

Everything from outside is untrusted: customer messages, files, web forms, and what the AI writes.

| Attack | What stops it | Where |
| --- | --- | --- |
| A message tells the AI to freeze or release money | The AI only fills a fixed form. Code checks it against the bank's records and decides | `app/ai/checks.py`, `app/fraud/decide.py` |
| A liar reports a real payment as theft | A permanent freeze also needs a warning sign in the bank's records | `app/fraud/score.py` |
| A stranger asks about, or wants to unfreeze, an account | No details for a caller who is not the owner. Lifting a freeze needs a one-time code, recent activity and proof of where the money came from | `app/worker/release.py` |
| Fake events sent to us | `/events` needs the secret key, compared in constant time | `app/web/events.py` |
| A victim's phone number ends up in a log | Every log line of both programs passes one filter that hides phone numbers, also in error reports | `app/private_logs.py` |
| SQL injection | Values are always sent apart from the SQL | `app/web/test_attacks.py`: 10 attack texts in every field of every route, in each test run |
| Script in a message or notice | Pages escape all text, and the browser may run only our own script files. Each small script inside a page is allowed by its exact hash | Content-Security-Policy in `app/web/site.py` and `app/web/main.py` |
| A hidden form on another site | Every form carries a secret token (CSRF), and no site may show our pages in a frame | `check_csrf` in `app/web/main.py` |
| Guessing passwords | 5 wrong tries for one email, or 30 from one address, then a 15 minute wait. Passwords are stored with scrypt and a salt | `too_many_tries` in `app/web/main.py` |
| A stolen sign-in cookie | The session lives in our database as a hash. Signing out ends it at once, and it ends by itself after 12 hours | `sessions` in `app/db/schema.sql` |
| One bank opens another bank's case | The server filters every read. A hidden case looks the same as a missing one: 404 | `app/web/page_data.py` |
| Someone breaks into the app | It runs as its own user without admin rights. It cannot write to the system, load drivers or see other programs | `deploy/hardening.conf` |
| Someone steals the deploy key | That key can only send a new version to our deploy script. It cannot open a shell | `deploy/deploy.sh` |
| A harmful package update | Exact versions are fixed, and `pip-audit` found no known hole on 1 January | `requirements.txt` |

**Also:** all traffic uses https. Only ports 22, 80 and 443 are open for web and admin work, and server login needs a key, not a password. The database and the app listen only inside the server. Secrets live in one file that only root and the app can read, never in GitHub. Sign-ins, failed tries and admin choices are written to the log, without emails or passwords.

**Not done:** no second sign-in step, no password reset, and no separate security test by other people. The admin password is in the server's settings file, so change it after the event. A harmful new version that passes our tests would still be deployed.

## 7. Known limits

- The scores and bars are our own choices, guided by research and tried on 12 sample cases and the practice problems.
- A theft story alone can never cause a permanent freeze: the bank's records must show a warning sign on the account. A liar can still pass by naming a really new account, or by first paying an honest person over 3 times their normal month. We accept this, because thieves borrow old, normal accounts too. Such a freeze is marked unsure. The owner can get it lifted if the records prove the money, for example regular payments from the same sender. A first payment from a stranger stays frozen until a bank officer checks it.
- A bank that is not connected shows less, so the trail there is marked unsure.
- Everything runs on one server. If it stops, so do we, until it is back and catches up.
- The pages need JavaScript. The older pages without it are still in the code, and one setting brings them back: [live.md](live.md).

## 8. Where to look in the code

| Part | Folder |
| --- | --- |
| Receive events | `app/web/events.py`, `app/worker/inbox.py` |
| Case work | `app/worker/theft.py`, `app/worker/release.py`, `app/worker/cases.py` |
| Requests to the city | `app/city/client.py`, `app/worker/actions.py` |
| Follow the money, score, choose the rule | `app/fraud/trace.py`, `score.py`, `rules.py` |
| AI, and the checks on its answers | `app/ai/steps.py`, `app/ai/checks.py` |
| Pages, their JSON data and the bank filter | `frontend/src/`, `app/web/api.py`, `app/web/main.py`, `app/web/page_data.py` |
| Tables | `app/db/schema.sql` |
