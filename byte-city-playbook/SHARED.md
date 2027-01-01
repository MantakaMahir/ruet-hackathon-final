# Shared prompts

Anyone can run these at any time.

## NEXT. What should I do now?

**When:** whenever you are not sure

**Fast line:**

```text
Read ../byte-city-playbook/SHARED.md and run only NEXT for Mantaka.
```

**Full prompt:**

```text
Follow AGENTS.md. Do not change any file.
Goal: tell me the one thing I should do now. My name is written after this prompt. If it is missing, ask.

Get the time in Bangladesh (UTC+6) and run git pull. Read docs/status/, docs/FEEDBACK.md, docs/scores.md and docs/SPEC.md if they exist. Read the "Who runs what" table in ../byte-city-playbook/README.md.

Answer in 6 lines or fewer:
1. Time now, next deadline, minutes left
2. Are we ON TIME or LATE, and why
3. My next prompt code
4. Who is waiting for me, and for what
5. If we are late: what to cut
```

## BUG. Fix a bug

**When:** something is broken

**Fast line:**

```text
Read ../byte-city-playbook/SHARED.md and run only BUG. Problem:
```

**Full prompt:**

```text
Follow AGENTS.md.
Goal: find the cause and make the smallest fix.

The problem or error is written after this prompt. Find the rest yourself: logs, recent commits and the related files. Read them before you say anything about them.

1. Repeat the problem. If you cannot, say so.
2. Give the most likely cause and prove it with one quick check. If it is wrong, try the next one.
3. Make the smallest fix, only in files my person owns. If the cause is in someone else's file, write a REQUEST for them and stop.
4. Show that the problem is gone and the demo path still works.

If two fixes fail, stop. Write down what you learned in the status file, and tell me to start a new chat with BUG.
```

## STUCK. Decide fast

**When:** 20 minutes on the same problem

**Fast line:**

```text
Read ../byte-city-playbook/SHARED.md and run only STUCK.
```

**Full prompt:**

```text
Follow AGENTS.md. Do not change code.
Goal: help us decide in 2 minutes.

Get the time in Bangladesh (UTC+6). Read the last commits, docs/status/, docs/SPEC.md and docs/question.md. Work out what we are stuck on and which MUST it affects. Tell me in one line, so I can correct you.

Give exactly 3 options:
A. fastest real fix
B. simpler version that still covers the MUST
C. cut it, and what we honestly tell the judges
For each: minutes, risk, effect on the demo. Recommend one.
Never suggest faking a result.
```

Show it to Mantaka. He decides.

## EXPLAIN. Understand the code

**When:** 11:00, 12:30 and during judging

**Fast line:**

```text
Read ../byte-city-playbook/SHARED.md and run only EXPLAIN.
```

**Full prompt:**

```text
Follow AGENTS.md. Do not change any file.
Goal: make sure I can explain our code to a judge.

Read the code and docs/status/. Choose the most important part of the demo path. If I wrote a name after this prompt, choose a part that the person did not build.

1. Explain it in 4 lines: what goes in, what happens, what comes out, what happens when it fails.
2. Name the file and function to open if a judge says "show me".
3. Name what could break, and what we do then.
4. Ask me 3 questions, one at a time. Tell me honestly if I am wrong.

If I miss two, explain it again with a simple everyday example.
```
