# Speed and cost

Measured on the live server on 1 January at 9:46, from our own database and logs. It covers 7 Test Runner runs with 6 cases, and 4 of them asked for a freeze. **This is a small sample.** Run R-1 used 9 real seconds for each city minute, and the others used 3.

## Numbers

| What | Result | Based on |
| --- | --- | --- |
| Message to first freeze request, no statement needed | 0.50, 1.53 and 1.91 city minutes (4.5 to 5.7 real seconds) | 3 cases |
| The same, when the bank needs the customer's statement | 6.43 city minutes. 5 of them are the wait for the customer | 1 case |
| Bank's answer to a freeze request | 7.6 city minutes on average, 14 at most | 5 accepted freezes |
| Event saved to event handled | 0.15 seconds on average, 0.32 at most | 64 events |
| AI reads a message (`gpt-6-luna`) | 3.5 seconds on average, $0.00028 | 8 calls |
| AI writes the reply and report (`gpt-6-luna`) | 4.1 seconds on average, $0.00024 | 5 calls |
| AI reads a file (`gpt-6-luna`) | 2.8 seconds, $0.00031 | 1 call |
| AI time for one closed case | 8.9 seconds on average | 5 cases |
| AI cost of one case | $0.0015 on average until 10:30. The dearest case until 11:00 cost $0.033, with second opinions from `gpt-6-sol`. Since 11:18 it is only asked if up to 10 points could move the decision over one of our bars | 42 cases for the average |
| A second opinion (`gpt-6-sol`) | 6.7 seconds and $0.0156 on average | 3 calls |
| A new bank document turned into rules (`gpt-6-sol`) | 15.2 seconds and $0.0119 on average | 3 calls |
| A customer question answered (`gpt-6-luna`) | 4.2 seconds and $0.0023 on average | 4 calls |
| Failed AI calls | 0 | 14 calls |
| Failed jobs | 0 | 55 jobs |
| Refused freeze requests | 0 | 5 answered requests |
| Memory: web, worker | 63 MB, 76 MB | One reading |
| CPU: web, worker | About 5% and 7% of one core | 2.5 minutes after a restart, start-up included |

Costs use the prices in our `.env`. We did not compare them with a bill.

## The slowest step

- **In our own work:** the AI reading the message. It takes about 3.5 of the 4.5 to 5.7 seconds before a freeze request. At 9 seconds per city minute that is about 0.4 city minutes.
- **Overall:** the bank's answer, 6 city minutes or more. We cannot make that faster, so what counts is asking early.

## The 3 best improvements

None of these is built.

| # | Change | Expected gain | Risk |
| --- | --- | --- | --- |
| 1 | Ask for the customer's statement before the AI has read the message, if the message names a transfer | About 3.5 real seconds, only for banks that need a statement (1 of 4 cases here) | We would open a case for some questions and quarrels too |
| 2 | Look up the customer's account and the named transfer while the AI is reading | Up to 0.3 to 2 real seconds, the time between opening a case and scoring it | Low. Lookups are free, but they count towards 10 requests a second |
| 3 | Shorten the instruction for reading a message, now about 2,200 tokens | Not measured. Cheaper for certain, perhaps faster | The AI may read Bangla or tricky messages worse, so run the 12 sample cases first |

Number 2 is the best one to start with: some gain, and little that can go wrong.

## Many events at once

Measured on 1 January at 12:47, on an empty Ubuntu machine on our own computer with 3 processors and 5.7 GB, like our server, and with a copy of the live data (157 cases). Everything went through nginx, while 20 officers loaded the case list again and again. The worker was on, but the events were empty ones without a case.

| Events at the same moment | Events | A second | Middle | 99% under | Slowest | Saved |
| --- | --- | --- | --- | --- | --- | --- |
| 5 | 500 | 90 | 41 ms | 426 ms | 495 ms | 500 of 500 |
| 20 | 1,000 | 103 | 153 ms | 517 ms | 547 ms | 1,000 of 1,000 |
| 100 | 3,000 | 66 | 1,004 ms | 6,006 ms | 6,612 ms | 3,000 of 3,000 |

The city waits 5 seconds for an answer. So 20 at the same moment are easy. At 100 none is lost, but a few answers come too late, and the city would send those events again. A copy is ignored. A full practice problem sends about 75 events in 11 minutes.

In the last row the officers were not signed in, so their pages were not measured there.

## Not measured

- How many cases the one worker can do at the same time
- Time and cost on the Evaluator
- Cases over many accounts, or with a rule change
