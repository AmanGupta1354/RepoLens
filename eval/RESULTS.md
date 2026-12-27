# Evaluation results

Written by `python eval/run_eval.py --score` from the saved results in `eval/expected/results/`. Do not edit.

## Goals

|  | Findings that are right (goal: 80%) | Known bugs found (goal: 60%) |
| --- | --- | --- |
| Test repositories | 11 of 13 (85%), reached | 10 of 15 (67%), reached |
| real-project | 2 of 7 (29%), missed | 0 of 2 (0%), missed |

Chat answers that cite the right file (goal: 85%): 17 of 20 (85%), reached

## Time and cost

| Repository | Code | Result | Time | Model calls | Tokens |
| --- | --- | --- | --- | --- | --- |
| library | 7 files, 334 lines | complete | 2 min 46 s | 20 | 50,023 |
| real-project | 100 files, 10,162 lines | partial | 4 min 38 s | 40 | 426,026 |
| snippets | 4 files, 186 lines | complete | 0 min 54 s | 7 | 22,952 |
| timesheet | 8 files, 247 lines | complete | 2 min 05 s | 15 | 48,811 |
| trips | 12 files, 371 lines | complete | 1 min 11 s | 13 | 50,828 |

## Findings

| Repository | Known bugs | Found | Missed | Other real problems | False alarms | Design notes |
| --- | --- | --- | --- | --- | --- | --- |
| library | 5 | L1, L2, L3, L4 | L5 | 0 | 0 | 0 |
| real-project | 2 | - | P1, P2 | 2 | 5 | 1 |
| snippets | 0 | - | - | 0 | 0 | 0 |
| timesheet | 5 | T1, T2, T4, T5 | T3 | 0 | 1 | 0 |
| trips | 5 | J2, J5 | J1, J3, J4 | 0 | 1 | 0 |

## What the second model adds

The same findings, scored before and after the second model checked them.

### Test repositories, 15 planted bugs

|  | Reported | Right (precision) | Known bugs found (recall) |
| --- | --- | --- | --- |
| Reviewer and scanners alone | 13 | 11 of 13 (85%) | 10 of 15 (67%) |
| After the second model | 13 | 11 of 13 (85%) | 10 of 15 (67%) |
| Only those the second model agreed with | 13 | 11 of 13 (85%) | 10 of 15 (67%) |

### real-project, 2 known bugs

|  | Reported | Right (precision) | Known bugs found (recall) |
| --- | --- | --- | --- |
| Reviewer and scanners alone | 13 | 2 of 13 (15%) | 0 of 2 (0%) |
| After the second model | 7 | 2 of 7 (29%) | 0 of 2 (0%) |
| Only those the second model agreed with | 4 | 2 of 4 (50%) | 0 of 2 (0%) |

## Chat

|  | Right |
| --- | --- |
| Questions that the code answers | 17 of 20 (85%) |
| Questions that the code does not answer, and the chat says so | 2 of 2 (100%) |

## Which models answered

| Repository | Reviewer | Second model | Chat |
| --- | --- | --- | --- |
| library | nemotron-3.5-super-vl-120b-a12b (2) | gemini-3.5-flash-lite (4) | gpt-oss-120b (3), gemini-3.5-flash-lite (1) |
| real-project | nemotron-3.5-super-vl-120b-a12b (10) | gemini-3.5-flash-lite (11) | gpt-oss-120b (3), gemini-3.5-flash-lite (6) |
| snippets | nemotron-3.5-super-vl-120b-a12b (2) | - | gpt-oss-120b (2), gemini-3.5-flash-lite (1) |
| timesheet | nemotron-3.5-super-vl-120b-a12b (2) | gemini-3.5-flash-lite (5) | gpt-oss-120b (2), gemini-3.5-flash-lite (1) |
| trips | nemotron-3.5-super-vl-120b-a12b (2) | gemini-3.5-flash-lite (4) | gpt-oss-120b (2), gemini-3.5-flash-lite (1) |

## What did not finish

- real-project: verify: 10 of 13 findings checked by a second model, 6 rejected. The limit of 40 model calls was reached.

## How to read this

- Each repository was analysed once. The models do not answer the same way every time, so another run gives other numbers.
- The numbers are small. With 15 planted bugs, one bug more or less changes recall by 7 points.
- The test repositories are small and were written for this test, by the same people who built RepoLens. Bugs in real
  projects can be harder to see.
- A finding counts as right if whoever read the code agrees with it, even if the bug was not planted. Two findings about the same
  bug count as two right findings, but as one bug found. Every judgement and its reason are in `eval/expected/results/`. Some are
  close calls, and nobody else has checked them.
- The time depends on how busy the free services are. The first repository of a run also waits for models that do not answer; the
  router then leaves them out for ten minutes.
- "Not finished" is part of the result: past 40 model calls, RepoLens stops and says what is missing.
