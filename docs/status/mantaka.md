08:51 | READY | MA1 question breakdown and team tracker | read docs/question.md and docs/TRACKER.md | city API docs not read yet
08:54 | READY | Test Runner on the VPS, localhost only | ssh -L 12028:127.0.0.1:12027 bdix-vps, then open http://localhost:12028 | no team registered there and no run started yet
08:59 | READY | SPEC.md and CONTRACT.md drafts, bank rules, city API map | read docs/SPEC.md, then docs/CONTRACT.md | nothing tested on the runner, stack not confirmed
09:09 | READY | Bank rule selection | call choose_rule() in app/fraud/rules.py. Test: .venv/Scripts/python -m pytest app/fraud | not tried against a live run
