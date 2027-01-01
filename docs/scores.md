# Test scores

| Time | Commit | What was tested | Passed | Thefts caught | Normal cases wrongly frozen |
| --- | --- | --- | --- | --- | --- |
| 09:50 | b064ec9 | 12 sample cases through the decision code, `python tests/run_cases.py` | 12 of 12 | 4 of 4 | 0 of 5 |
| 09:58 | 05b607e | The same, after the liar check was added | 12 of 12 | 4 of 4 | 0 of 5 |
| 10:38 | c4cd30b | The same, on the newest code | 12 of 12 | 4 of 4 | 0 of 5 |

Live runs, with the real AI, the Test Runner and the deployed app. 9 seconds per city minute is the real speed:

| Time | Problem | Speed | Result |
| --- | --- | --- | --- |
| 10:25 to 10:34 | test-1 | 9 s | Both cases right and closed in time |
| 10:25 to 10:37 | test-8 | 9 s | All 9 cases closed in time. 334,615 of 355,000 Tk frozen, 3 releases and 1 stranger refused, $0.028 for the AI |
| 10:40 | test-7, D10, D12 | 3 s | All right and closed in time |
| 10:40 | test-4 | 3 s | The money was frozen, but **2 of 3 cases were not closed**. The AI provider said "wait 60 seconds" and we waited. Fixed at 10:50: a busy model is not waited for, and the last text gets only the time that is left |

**What the first table does not cover:** the AI did not read the messages. We typed in what it should read. Replies, timing, real bank answers and the 9-second clock were not tested. The cases were written by us, so this is not an accuracy figure for real life.

**If the AI misreads the story:** the 4 theft cases depend on it. Read as unclear, a quarrel or a wrong number, none of them gets a permanent freeze.
