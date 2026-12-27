# Evaluation results

Written by `python eval/run_eval.py --score` from the saved results in `eval/expected/results/`. Do not edit.

## Goals

|  | Findings that are right (goal: 80%) | Known bugs found (goal: 60%) |
| --- | --- | --- |
| Test repositories | 11 of 14 (79%), missed | 10 of 15 (67%), reached |
| real-project | 1 of 5 (20%), missed | 0 of 2 (0%), missed |

Chat answers that cite the right file (goal: 85%): 17 of 20 (85%), reached

## Time and cost

| Repository | Code | Result | Time | Model calls | Tokens |
| --- | --- | --- | --- | --- | --- |
| library | 7 files, 334 lines | complete | 3 min 36 s | 17 | 70,297 |
| real-project | 100 files, 10,162 lines | partial | 5 min 25 s | 39 | 654,373 |
| snippets | 4 files, 186 lines | complete | 1 min 05 s | 9 | 36,857 |
| timesheet | 8 files, 247 lines | complete | 3 min 00 s | 22 | 72,683 |
| trips | 12 files, 371 lines | complete | 1 min 32 s | 11 | 72,315 |

## Findings

| Repository | Known bugs | Found | Missed | Other real problems | False alarms | Design notes |
| --- | --- | --- | --- | --- | --- | --- |
| library | 5 | L1, L2, L3 | L4, L5 | 0 | 0 | 0 |
| real-project | 2 | - | P1, P2 | 1 | 4 | 0 |
| snippets | 0 | - | - | 0 | 0 | 0 |
| timesheet | 5 | T1, T2, T3, T4, T5 | - | 0 | 3 | 0 |
| trips | 5 | J2, J5 | J1, J3, J4 | 0 | 0 | 0 |

## What the second model adds

The same findings, scored before and after the second model checked them.

### Test repositories, 15 planted bugs

|  | Reported | Right (precision) | Known bugs found (recall) |
| --- | --- | --- | --- |
| Reviewer and scanners alone | 15 | 12 of 15 (80%) | 11 of 15 (73%) |
| After the second model | 14 | 11 of 14 (79%) | 10 of 15 (67%) |
| Only those the second model agreed with | 14 | 11 of 14 (79%) | 10 of 15 (67%) |

### real-project, 2 known bugs

|  | Reported | Right (precision) | Known bugs found (recall) |
| --- | --- | --- | --- |
| Reviewer and scanners alone | 8 | 1 of 8 (12%) | 0 of 2 (0%) |
| After the second model | 5 | 1 of 5 (20%) | 0 of 2 (0%) |
| Only those the second model agreed with | 3 | 1 of 3 (33%) | 0 of 2 (0%) |

## Chat

|  | Right |
| --- | --- |
| Questions that the code answers | 17 of 20 (85%) |
| Questions that the code does not answer, and the chat says so | 2 of 2 (100%) |

## Which models answered

| Repository | Reviewer | Second model | Chat |
| --- | --- | --- | --- |
| library | gemini-3.5-flash-lite (2) | nemotron-3.5-super-vl-120b-a12b (3) | gpt-oss-120b (3), gemini-3.5-flash-lite (1) |
| real-project | gemini-3.5-flash-lite (17) | nemotron-3.5-super-vl-120b-a12b (8) | gpt-oss-120b (3), gemini-3.5-flash-lite (6) |
| snippets | gemini-3.5-flash-lite (2) | - | gpt-oss-120b (2), gemini-3.5-flash-lite (1) |
| timesheet | gemini-3.5-flash-lite (1), nemotron-3.5-super-vl-120b-a12b (1) | gemini-3.5-flash-lite (5), nemotron-3.5-super-vl-120b-a12b (4) | gpt-oss-120b (2), gemini-3.5-flash-lite (1) |
| trips | gemini-3.5-flash-lite (2) | nemotron-3.5-super-vl-120b-a12b (3) | gpt-oss-120b (2), gemini-3.5-flash-lite (1) |

## What did not finish

- real-project: vectors: No model could answer for role 'embeddings'. nemotron_embed: HTTP 400: Function id 'df5396b2-ecdb-45f0-9a79-d1cc9a18d769': DEGRADED function cannot be invoked; gemini_embed: HTTP 429: You exceeded your current quota, please check your plan and billing details. For more information on this error, head to: https://aistudio.google.com/docs/rate-limits. To monitor your current usage, h; nomic_embed: disabled in config.yaml

## How to read this

- This page shows one run of each repository. The models do not answer the same way every time, so another run gives other numbers.
- The numbers are small. With 15 planted bugs, one bug more or less changes recall by 7 points.
- The test repositories are small and were written for this test, by the same people who built RepoLens. Bugs in real
  projects can be harder to see.
- A finding counts as right if whoever read the code agrees with it, even if the bug was not planted. Two findings about the same
  bug count as two right findings, but as one bug found. Every judgement and its reason are in `eval/expected/results/`. Some are
  close calls, and nobody else has checked them.
- The time depends on how busy the free services are. The first repository of a run also waits for models that do not answer; the
  router then leaves them out for ten minutes.
- "Not finished" is part of the result: past 40 model calls, RepoLens stops and says what is missing.
