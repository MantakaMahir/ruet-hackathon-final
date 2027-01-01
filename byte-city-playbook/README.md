# Byte City playbook

Prompts for our 3-person team. **You do not fill in blanks.** Each prompt reads our progress from files in the project repo, checks the clock, does the work, and saves the result for the next person.

This repo holds planning notes only. There is no source code in it. The project itself goes in a **new** repo, created after the question is revealed.

## How to run a prompt

**Fast way:** keep this folder next to the project folder. Open your AI coding tool in the project folder and type one line:

```text
Read ../byte-city-playbook/MANTAKA.md and run only MA1.
```

**Copy way:** open your file on GitHub, press the copy button on the prompt, and paste it.

If your tool asks for permission to read the playbook folder, allow it. If it cannot, use the copy way, and ask Ismail to paste TOPICS.md into the chat when MA4 or MA5 needs it.

## Don't know what to do next?

```text
Read ../byte-city-playbook/SHARED.md and run only NEXT for Mantaka.
```

Change the name to Ismail or Mobin. It reads the clock and everyone's status, then tells you the one thing to do now.

## Who runs what

| Time | Mantaka ([file](MANTAKA.md)) | Ismail ([file](ISMAIL.md)) | Mobin ([file](MOBIN.md)) |
| --- | --- | --- | --- |
| 8:30 | Read the question on screen | **IS1** start the repo, **IS2** check the paper | Read the question on screen |
| 8:50 | **MA1** break down the question | **IS3** technical edge | **MO1** user and facts |
| 9:05 | **MA2** compare ideas, **MA3** attack the winner | Joins the decision | Joins the decision |
| 9:20 | **MA4** spec and contract | **IS4** blank app live | **MO2** 12 test cases |
| 9:45 | **MA5** AI instructions | **IS5** next backend piece (repeat) | **MO3** next screen (repeat) |
| **11:00** | **One real case works live** | | **MO4** test and score |
| 11:00 | **MA5** again after each score | **IS5**, then **IS6** optimise at 11:45 | **MO3**, then **MO4** at 12:00 |
| **12:30** | **No new features. MA6** judge us | One fix, then **IS8** ship check | **MO4** full test |
| 1:00 | Prayer and lunch | Prayer and lunch | Prayer and lunch |
| 2:30 | **MA7** pitch | One fix, **IS7** README | One fix, **MO4** last test |
| 3:15 | Check the submission | **IS8** ship check | Backup video |
| **3:30** | **Submit** | | |
| 4:00 | **MA8** question practice, all together | **EXPLAIN** | **EXPLAIN** |

Any time: **NEXT**, **BUG**, **STUCK**, **EXPLAIN** in [SHARED.md](SHARED.md).

## Where progress is saved (in the project repo)

| File | Written by | Used by |
| --- | --- | --- |
| `docs/question-check.md`, `docs/question-pages/` | IS2 | MA1 |
| `docs/question.md` | MA1 | Everyone |
| `docs/ideas/`, `docs/facts.md` | MA2, IS3, MO1 | MA2, MA7 |
| `docs/decision.md` | MA2, MA3 | MA4 |
| `docs/SPEC.md`, `docs/CONTRACT.md` | MA4 | Everyone |
| `docs/live.md` | IS4 | MO4, MA6 |
| `docs/scores.md`, `docs/FEEDBACK.md` | MO4 | MA5, IS5, MO3, MA7 |
| `docs/speed.md` | IS6 | MA7 |
| `docs/pitch.md` | MA7 | MA8 |
| `docs/status/` | Everyone | NEXT |

## Ask the organisers first

The rules allow planning notes but no source code written before the event. They do not mention prompts or AI rule files. Ask if you may use this playbook, and if RULES.md may be copied into the project repo. If they say no to the copy, IS1 must write a short AGENTS.md on the day instead.

## Tonight

1. Fill in [TEAM.md](TEAM.md). This is the only form in the playbook.
2. Everyone clones this repo and checks that the fast way works.
3. Do a 15-minute test with the old bKash question: IS1, IS2, MA1. Then delete that test repo.
