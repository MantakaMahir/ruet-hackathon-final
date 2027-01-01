09:23 | READY | VPS ready: https address, PostgreSQL, nginx site, web and worker services | https://golden-hour.160-236-58-81.sslip.io (502 until the app is deployed). DATABASE_URL is in /opt/golden-hour/.env | services not started, because app/web/main.py and app/worker/main.py are not in the repo yet
09:30 | READY | docs/architecture.md: how it works, why, limits | open it on GitHub, both diagrams were drawn to check them | -
09:47 | READY | STEP 1: docs/live.md, how to run, restart, roll back and switch to the Evaluator | follow it on the server | stop and start by hand, automatic rollback and the switch are not tested
09:46 | READY | STEP 2: README.md | follow "Run it on your computer" | web app, sample data, 3 clicks and tests were tried on my laptop. The worker was not run locally
09:47 | READY | STEP 3: docs/speed.md, real numbers from the live database | read the first table | only 6 cases, no test with many messages at once
09:47 | REQUEST | Mantaka: look up the customer's account and named transfer while the AI reads the message | docs/speed.md, improvement 2. In app/worker/messages.py | up to 2 seconds faster, low risk
09:47 | REQUEST | Mantaka: ask for the statement before the AI read, if the message names a transfer | docs/speed.md, improvement 1 | about 3.5 seconds faster for banks that need it, but opens a case for some questions
09:47 | REQUEST | Mantaka: shorten app/ai/instructions/read_message.md | docs/speed.md, improvement 3 | gain not measured, run the 12 sample cases first
