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
| 11:00 to 11:13 | test-8, **both services off for 2 minutes** | 9 s | No event lost and no money frozen twice, but **1 of 9 cases was not closed**: 130,000 Tk was frozen, its final answer was missing. Each case followed the money again, one after another, in the last 27 seconds. Fixed at 11:18: they share one lookup |
| 11:00 to 11:13 | test-7, in the same 2-minute stop | 9 s | All right and closed in time |
| 11:19 to 11:32 | test-8 | 9 s | All 9 cases closed in time. 334,615 of 355,000 Tk frozen. The owners heard it as soon as the money was frozen for good. $0.032 for the AI |
| 11:19 to 11:31 | test-4 | 9 s | All 3 cases closed in time. 215,000 of 215,000 Tk frozen, 1 stranger refused. $0.004 for the AI |
| 11:42 to 11:54 | test-8, after the security fixes | 9 s | All 9 cases closed in time, the same amounts. One freeze request was refused with 503 and sent again, one got no answer (504) and was found in the bank's own list. $0.034 for the AI |
| 11:42 to 11:53 | test-4, after the security fixes | 9 s | All 3 cases closed in time, the same amounts. $0.004 for the AI |
| 11:53 to 12:01 | test-3, test-5, test-6 | 3 s | All 7 cases closed in time. 120,000 of 140,000 Tk frozen. An honest student's 8,000 Tk was released after the identity check, 2 releases and 1 stranger refused. One freeze got no answer (504) and was found in the bank's own list |

**What the first table does not cover:** the AI did not read the messages. We typed in what it should read. Replies, timing, real bank answers and the 9-second clock were not tested. The cases were written by us, so this is not an accuracy figure for real life.

**If the AI misreads the story:** the 4 theft cases depend on it. Read as unclear, a quarrel or a wrong number, none of them gets a permanent freeze.
