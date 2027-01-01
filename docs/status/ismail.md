09:23 | READY | VPS ready: https address, PostgreSQL, nginx site, web and worker services | https://golden-hour.160-236-58-81.sslip.io (502 until the app is deployed). DATABASE_URL is in /opt/golden-hour/.env | services not started, because app/web/main.py and app/worker/main.py are not in the repo yet
09:30 | READY | docs/architecture.md: how it works, why, limits | open it on GitHub, both diagrams were drawn to check them | -
09:47 | READY | STEP 1: docs/live.md, how to run, restart, roll back and switch to the Evaluator | follow it on the server | stop and start by hand, automatic rollback and the switch are not tested
09:46 | READY | STEP 2: README.md | follow "Run it on your computer" | web app, sample data, 3 clicks and tests were tried on my laptop. The worker was not run locally
09:47 | READY | STEP 3: docs/speed.md, real numbers from the live database | read the first table | only 6 cases, no test with many messages at once
09:47 | REQUEST | Mantaka: look up the customer's account and named transfer while the AI reads the message | docs/speed.md, improvement 2. In app/worker/messages.py | up to 2 seconds faster, low risk
09:47 | REQUEST | Mantaka: ask for the statement before the AI read, if the message names a transfer | docs/speed.md, improvement 1 | about 3.5 seconds faster for banks that need it, but opens a case for some questions
09:47 | REQUEST | Mantaka: shorten app/ai/instructions/read_message.md | docs/speed.md, improvement 3 | gain not measured, run the 12 sample cases first
09:47 | READY | STEP 4: six backend answers, below | read them, then open each file | bank without an answer, a long stop and AI down were read in the code, not seen live
09:47 | REQUEST | Mantaka: when working out free money on an account, also subtract other cases' waiting freeze requests | freeze() in app/worker/theft.py | found by reading, not seen live
09:47 | READY | STEP 5: docs/submission.md, draft of the form | fill in the team name and reference | logins not tried, repository still private, officer corrections not built

## Backend: 6 questions a judge may ask

**1. What happens when the same event arrives twice?**
It is saved once. The run and the event number `n` are unique together, so the second copy is ignored, and the city still gets `200`. Open `app/worker/inbox.py`, `save_event`. Tested by `test_same_event_twice_is_saved_once`.

**2. What happens when a bank does not answer a freeze?**
It may have worked, so we do not simply send it again. We mark it `UNKNOWN` and count its money as frozen. Then we look in the city's case file, and after that in the bank's list of requests. Only if it is in neither do we send it again, with the same key. If the bank says it is down (`503`), the request did not happen, so we send it again after 3 seconds. Open `app/worker/actions.py`, `find_out`. Not seen on a live run yet.

**3. What happens when the backend stops in the middle of a run?**
Everything is in the database. At start, unfinished jobs run again, half-sent requests become `UNKNOWN`, and we ask the city for its full event list and save what we missed. Open `app/worker/main.py`, `work`, and `app/worker/runs.py`, `catch_up`. Seen live: a deploy restarted us during R-4 and R-5, and no event was lost. A stop of several minutes is not tested.

**4. How do we keep two runs with the same id apart?**
Each run gets our own id, `run_key`. If a bank joins `R-1` with a new token, it is a new run, and the old one is ended. Open `app/worker/inbox.py`, `find_run`. **Gap:** only `BANK_JOINED` events carry a token. Any other event goes to the newest run with that id, so an event that arrives before the new run's first `BANK_JOINED` would go to the old run.

**5. How do we stop two cases from freezing the same money?**
Two messages about one transfer join one case, because a transfer can belong to only one case. We follow all thefts of a run together, so each stolen Taka belongs to one case. A case never freezes more than was stolen from it, or more than is free on the account. Open `app/worker/cases.py`, `case_keys`, `app/worker/money.py`, `follow_money`, and `app/fraud/decide.py`, `cap_to_case_total`. **Gap:** when we work out what is free on an account, we do not subtract another case's request that is still waiting. The bank should then refuse with `INSUFFICIENT_BALANCE`.

**6. What happens when the AI is down?**
Each AI step gets 20 seconds and one retry. Then code finds the ids and amounts itself and uses fixed texts, so the case goes on. Because nobody understood the story, the score cannot pass 64, so there is no permanent freeze, only a temporary one where the bank allows it. Open `app/ai/steps.py`, `read_message`, and `app/fraud/score.py`, `UNKNOWN_STORY_CAP`. **Gap:** without AI every message is `UNCLEAR`, so an ordinary question also opens a case.

09:58 | READY | Branch `type-fixes`: types in every backend function, 0 type errors in all Python files (Pyright, basic), and independent account lookups run together | `git diff origin/main origin/type-fixes` | Tests: 326 passed, 8 skipped. Sample cases: 12 of 12. One real AI read worked. Not tested: a Test Runner run
In: nothing new. What happens: the same decisions, with checked types; the main files are `app/worker/money.py` and `app/ai/steps.py`. Out: the same results. If it fails: a missing database row now stops that step with a clear error.
09:58 | REQUEST | Mantaka: the branch also changes types in your `app/ai/` and `app/fraud/`. Please say yes or no, pause changes in `app/`, and tell us when the live runs are finished. The merge restarts the app.
09:58 | REQUEST | Mobin: the branch also changes `app/web/main.py`, `app/web/page_data.py`, `app/web/test_privacy.py` and `tests/run_cases.py`, types only. Please say yes or no.

10:12 | READY | Branch `fix/misleading`: five ways to mislead the app, three fixed and two flagged | `python -m pytest app/worker` | 341 passed, 8 skipped. Sample cases: 12 of 12. Not tested: a Test Runner run
In: several callers in one case, or a request to lift a freeze. What happens: the owner of the account decides the story, and only one code counts (`app/worker/caller.py`, `release.py`). Out: the same decisions, plus a doubt on the case page when proof is weak. If it fails: an account that does not exist no longer stops the case.
10:12 | REQUEST | Mantaka: please review `fix/misleading`. A freeze that rests only on a new account, other reports or a police report is still made, but now marked unsure. Is that what you want?

12:17 | READY | Branch `code-quality`: every parameter and return value of all 929 Python functions has a type | open any file in the IDE, or run Pyright: `pyrightconfig.json` now reports a missing type as an error | 649 tests passed, 9 skipped. Sample cases: 12 of 12. Every web route is the same as before. Not tested: a Test Runner run
In: nothing new. What happens: the same decisions. `Row` in `app/types.py` is one database row or JSON object. Out: the same answers. If it fails: the checker names the file and the line before the code runs.
12:17 | REQUEST | Mantaka and Mobin: the branch adds types to your files too (`app/ai`, `app/fraud`, `app/web`, `tests`). Please review it. Merge only when no test run is active, because a merge restarts the app.

12:28 | READY | Branch `page-lists`: messages, cases, documents and the steps of a case are shown in pages | sign in, open Messages, then press Next | 16 checks in a real browser, 653 tests passed, 8 skipped. Not tested: Safari, Firefox, real cases on the live site
12:28 | REQUEST | Mobin: the branch changes your pages in `frontend/`. Please look at it. Merge only when no test run is active.
