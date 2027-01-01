09:23 | READY | VPS ready: https address, PostgreSQL, nginx site, web and worker services | https://golden-hour.160-236-58-81.sslip.io (502 until the app is deployed). DATABASE_URL is in /opt/golden-hour/.env | services not started, because app/web/main.py and app/worker/main.py are not in the repo yet
09:30 | READY | docs/architecture.md: how it works, why, limits | open it on GitHub, both diagrams were drawn to check them | -
09:47 | READY | STEP 1: docs/live.md, how to run, restart, roll back and switch to the Evaluator | follow it on the server | stop and start by hand, automatic rollback and the switch are not tested
09:46 | READY | STEP 2: README.md | follow "Run it on your computer" | web app, sample data, 3 clicks and tests were tried on my laptop. The worker was not run locally
