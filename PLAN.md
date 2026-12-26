# RepoLens plan

Status: plan approved on 26 Dec 2026. Phase 0 is built and tested with mocks; the live provider check still needs keys in `.env`.

**Change from the brief (26 Dec 2026):** the Docker sandbox is removed. RepoLens reads code and never runs it, so
the CONFIRMED label is gone too.

## 1. What I checked (26 Dec 2026)

| Item | Result |
|---|---|
| `moonshotai/kimi-k3.1-pro`, `z-ai/glm-5.3-flash` | In NVIDIA's public model list. This does not prove your key can call them: forum users report 404s on listed models. |
| `gemini-4-hydrogen`, `gemini-3.5-flash-lite` | In Google's docs, both free of charge on the free tier |
| Groq `openai/gpt-oss-120b` | Groq's free-tier page shows your numbers (10 RPM, 100 RPD, 8K TPM, 200K TPD). Some third-party pages differ. |
| Embedding models | `nvidia/nemotron-3.5-embed-1b` is in NVIDIA's list; `gemini-embedding-2` is free on Google's free tier |
| Windows packages | Prebuilt Windows wheels exist for Tree-sitter and its three grammars, ChromaDB, Semgrep and Ruff. Python 3.13 is fine. |
| Reference projects | gitdiagram, CodeWiki, deepwiki-open: MIT. Aider, vulnerability-harness: Apache-2.0. |
| Evaluation repo | HEAD is currently 6450edd. 100 code files (49 JSX, 40 Python, 11 JS), 10,162 lines, 416 KB, so roughly 104K tokens. |

Your machine: Python 3.13, Node 22, Git, Ollama and gh are installed. Ollama is
**not running**. Ruff, Bandit, Semgrep and Gitleaks are **not installed**.

**Not checked:** whether your keys work, your account's real limits, and model speed. Phase 0 measures
these. Until then, the 2-10 minute target is a goal, not a finding.

## 2. Limits that shape the design

1. **Hydrogen allows 20 requests a day.** At 6 per repo that is three full analyses a day. After that the
   verifier uses GLM.
2. **Groq allows 8K tokens a minute.** At about 5K per question, that is roughly one question a minute and
   40 a day. Faster questions go to Flash-Lite.
3. **40 calls do not cover four separate lenses on every module.** The top modules get two calls each and the
   rest get one combined call. The report lists files that were not reviewed.
4. **Evaluation needs more than one day of Hydrogen quota:** 5 repos x 6 calls = 30, against 20 a day.
   Results are cached, so a run can stop and continue the next day.

### Call budget for one analysis

| Stage | Max calls | Notes |
|---|---:|---|
| File notes | 6 | several files per call |
| Summary | 1 | |
| Architecture | 1 | |
| Review | 10 | top 3 module groups x 2 calls, next 4 groups x 1 call |
| Verify | 12 | one per finding, highest severity first; at most 6 on Hydrogen |
| Reserve | 10 | retries, JSON repairs, fallbacks |
| **Total** | **40** | |

Every request sent counts, including failed ones. Embedding requests and chat are counted separately,
because chat happens after the analysis. Findings beyond the 12 verified stay LIKELY, marked "not verified".

## 3. How each stage works

**Ingest.** Strict URL pattern. Shallow clone with hooks, submodules, LFS filters and credential prompts off.
The clone is stopped if it passes 100 MB. The commit SHA plus a hash of config and prompt versions is the
cache key, so the same commit is not analysed twice. The evaluation script can pin a commit; the public API cannot.

**Parse and rank.** Tree-sitter extracts symbols, imports, calls, routes and entry points. Import edges are
exact. Call edges are matched by name and marked `exact` or `ambiguous`. Frontend `fetch`/`axios` paths are
matched to backend routes. PageRank runs on this graph, with boosts for entry points and security-sensitive code.

**Repo map.** About 5K tokens: file ID, path, main symbols, used by. LLM stages get this, not full source.

**Search.** One chunk per function or class; very long ones split at statement boundaries. FTS5 and ChromaDB
results are merged with reciprocal rank fusion, which needs no score tuning.

**Router.** For each role: check cache -> check budget -> wait for the rate limiter -> call -> validate JSON ->
one repair attempt -> otherwise next model. A provider that keeps failing is skipped for a while (circuit breaker).

**Architecture.** The LLM picks up to 25 files and the edges between them. Our code then decides:

| Evidence in the graph | Result |
|---|---|
| Exact import, exact call, or exact route match | solid line |
| Ambiguous call name, or route matched only by pattern | dashed line ("inferred") |
| Nothing | dropped and logged |

**Review and evidence gate.** Scanner results and reviewer findings share one format. The gate compares each
quote with the file. Trailing spaces are ignored; nothing else is. Overlapping findings are merged.

**Verify.** A second agent sees only the finding and the relevant code, never the reviewer's reasoning, and tries to
disprove it. The router avoids the model that wrote the finding. One call returns a verdict, the reason with cited
lines, a trigger input that should show the bug, and a normal control input that should not.

| Label | Meaning |
|---|---|
| LIKELY | The quote matches the file and the verifier could not disprove it. Not executed. |
| LIKELY, not verified | The quote matches, but the call budget ran out before the second check |
| DESIGN NOTE | A judgement, not a testable bug |
| REJECTED | The verifier disproved it. Hidden by default, kept in the logs. |

The verifier's cited lines go through the same evidence gate. The "Proof" section shows the quoted code, the
verifier's reasoning, and the trigger and control inputs, marked "worked out by reading, not run".

Known limit, which the README will state: two models can agree and both be wrong. LIKELY is not proof.

**Chat.** Per request: about 3.5K tokens of code, 0.5K history, 0.3K instructions, 0.7K answer. Citations that
do not exist are removed, and an answer left without any says the code does not show it.

## 4. Storage

SQLite tables: `analyses`, `stages`, `files`, `symbols`, `edges`, `chunks` (plus an FTS5 table), `findings`,
`chat_messages`, `llm_cache`, `llm_calls`, `daily_usage`. ChromaDB has one collection per analysis and
embedding model. Clones and data live in `data/`, which is git-ignored. If the server restarts mid-job, that
job is marked interrupted, and a rerun reuses cached LLM results.

## 5. Interface

Audience: students and developers reading unfamiliar code. The visual idea is a **marked-up source listing**:
the accent colour works like a highlighter pen and always means "this is the evidence".

- **Primary** deep pine `#0F4C4A`: brand, buttons, navigation.
- **Secondary** muted teal-slate `#5B7C7A`: supporting text and lines.
- **Accent** highlighter yellow `#F2C230`: cited lines and the active citation only.
- Cool off-white background, near-black ink, IBM Plex Sans and Plex Mono, Lucide icons.
- Severity has its own small set of colours and always a text label.

Two screens: a landing page with the URL input, and a results page. On results, a code pane sits beside the
tabs, so clicking a citation never loses your place. On mobile it opens as a full-screen sheet. The landing
page has a slow line-graph background that stops under reduced-motion settings.

There is **no sign-in page**. Your general design guidelines suggest one, but this brief has no accounts and
the app runs locally for one person.

## 6. Phases

| # | Deliverable | Done when |
|---|---|---|
| 0 | `.gitignore` and `.env.example` first; then git repo, skeleton, config, `check_providers.py` | Script reports models, latency and gaps for each role with your keys |
| 1 | Ingest, parser, graph, ranking, file tree, repo map | Tests pass for URL checks, limits, symlinks and exact line ranges; evaluation repo parses |
| 2 | LLM router | Mocked tests pass for 429, timeout, bad JSON, fallback, breaker, budget and cache |
| 3 | Index, file notes, summary, chat, minimal UI | Citations are validated; index never mixes models |
| 4 | Architecture | Fake edges are dropped; hostile labels are escaped; diagram renders |
| 5 | Scanners, reviewer, evidence gate | Altered quotes are dropped; missing scanners are reported |
| 6 | Verifier | Mocked tests pass for each label; it never sees the reviewer's reasoning; bad citations are dropped |
| 7 | UI polish, Markdown export, README | All states work on desktop and mobile; keyboard and contrast checked |
| 8 | Evaluation | Report with precision, recall, time, calls, tokens and the agent comparison |

Unit tests run without keys or network.

## 7. Evaluation

- **Fixtures:** 3 small repos with 5 planted bugs each, plus one clean repo. The answer key sits outside the
  fixture folders, and fixture code has no hints. The bugs differ from those in the real evaluation repo.
- **A match** means the same file, overlapping lines (within 3) and the same underlying problem.
- **Precision** counts LIKELY findings; design notes are reported separately. An unplanted finding
  that looks real is judged by hand, and the judgement is recorded.
- **Agent comparison:** score the same findings before and after the verifier. This isolates what the verifier
  adds and needs almost no extra quota.
- **Chat:** 20 questions, scored on whether the right file is cited.
- With 15 planted bugs, one bug moves recall by about 7 points. The report will show counts beside percentages.

## 8. Choices to confirm

I will use these defaults unless you say otherwise.

| # | Choice | Default | Why |
|---|---|---|---|
| 1 | Extra API routes | Add `GET /api/analyses/{id}/files/{path}` and `GET /api/health` | The code viewer needs file text; the UI needs to know if a key or scanner is missing. |
| 2 | Embeddings | `nvidia/nemotron-3.5-embed-1b`, then `gemini-embedding-2`, then Ollama | Final choice after Phase 0 shows which works. One model per index. |
| 3 | Verifier's last fallback | Add `gemini-3.5-flash-lite` after GLM | If GLM wrote the finding and Hydrogen is used up, no independent model is left. |
| 4 | Agent tools | None | Stricter than "read-only tools", and simpler to explain. |

## 9. What you need to do

- **End of Phase 0:** copy `.env.example` to `.env` and add your keys yourself. Do not paste them in chat.
- **Phase 5:** Gitleaks is a separate program, not a Python package. I will ask before installing it.

## 10. Main risks

| Risk | Response |
|---|---|
| Free models are slow or missing | Phase 0 measures this first; models are swapped in `config.yaml` |
| Quotas change | Limits are config; 429 headers override them at run time |
| 10 minutes is not reachable | Finished tabs appear as they are ready; a deadline returns a partial report |
| More false positives, since nothing is executed | Strict evidence gate, independent verifier, and measured precision in Phase 8 |
| Weak recall from few review calls | Rank files well, feed scanner hits to the reviewer, and publish the measured number |
