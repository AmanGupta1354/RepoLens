# RepoLens

Paste a public GitHub URL and understand the codebase: a cited summary, a file tree, an architecture diagram,
a code review with evidence, and a chatbot that answers with file and line references.

RepoLens runs on free LLM tiers and only ever **reads** code. It never runs a repository's code or installs its
dependencies.

> **Public repositories only:** free LLM providers may use submitted code.

## Status

RepoLens is being built in phases.

| Phase | What it adds | State |
|---|---|---|
| 0 | Project setup, configuration, provider check | Done |
| 1 | Safe download, code parsing, dependency graph, file tree | Done |
| 2 | LLM router with rate limits, fallbacks and caching | Done |
| 3 | Search, summary and chat | Done |
| 4 | Architecture diagram | Done |
| 5 | Scanners, code review and evidence checks | Done |
| 6 | Independent verifier | Planned |
| 7 | Detailed explanation, page index and a question bar on every page | Planned |
| 8 | Interface polish and Markdown export | Planned |
| 9 | Evaluation | Planned |

## Setup

You need Python 3.11 or newer, Node.js 22 or newer, and Git.

**1. Install**

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend/requirements-dev.txt
npm --prefix frontend install
```

macOS and Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt
npm --prefix frontend install
```

**2. Install the code scanners** (optional)

The review also works without them, and the page says which ones did not run. They get their own environment, because
Semgrep needs other versions of some packages.

Windows (PowerShell):

```powershell
python -m venv .venv-tools
.venv-tools\Scripts\python -m pip install -r backend/requirements-tools.txt
```

macOS and Linux:

```bash
python3 -m venv .venv-tools
.venv-tools/bin/python -m pip install -r backend/requirements-tools.txt
```

[Gitleaks](https://github.com/gitleaks/gitleaks/releases) finds many more kinds of secrets than the built-in check. It is a
single program: put it on your `PATH`, or next to the other scanners in `.venv-tools/Scripts` (Windows) or
`.venv-tools/bin`.

**3. Add your keys**

Create a file named `.env` in the project folder. Git ignores it, so it stays on your computer.

```
NVIDIA_API_KEY=
GEMINI_API_KEY=
GROQ_API_KEY=
```

Free keys: [NVIDIA](https://build.nvidia.com), [Gemini](https://aistudio.google.com/apikey),
[Groq](https://console.groq.com/keys).

**4. Check the keys and models**

```
python scripts/check_providers.py
```

This sends one tiny request to each configured model and reports which ones answer. It can take up to 90 seconds,
because some free models are slow.

**5. Start the app**

```
python scripts/dev.py
```

Open http://localhost:5173. Press Ctrl+C to stop.

## What it does today

Steps 1 to 5 and the scanners use no AI models. Without any keys you still get the file tree, the ranking and the scanner
reports.

1. **Download.** Accepts only `https://github.com/owner/repo`. Files are read straight from Git's storage and never
   checked out, so hooks, submodules and symlinks in the repository have no effect. Limits: 100 MB, 3,000 readable
   files and 1 MB per file. Vendored, generated, minified, binary and lock files are skipped, with the reason shown.
2. **Hide secrets.** Keys and passwords are replaced before anything is stored or sent to a model. The review lists the
   lines where they were, never the values.
3. **Parse.** [Tree-sitter](https://tree-sitter.github.io) finds functions, classes, imports, calls and HTTP routes
   in Python, JavaScript, TypeScript, JSX and TSX, with exact line numbers.
4. **Connect and rank.** Imports, calls and frontend-to-backend requests become a graph. PageRank orders the files,
   with boosts for entry points, HTTP handlers and security-sensitive code.
5. **Index.** The code is split into one piece per function or class and becomes searchable by words. The most important
   pieces also become searchable by meaning, using embeddings.
6. **Overview.** A fast model describes each file in one sentence. A stronger model then writes the overview, the main
   parts, the setup steps and a reading order.
7. **Architecture.** A model picks the files that matter most and suggests how they connect. RepoLens keeps an arrow only
   if it found that import, call or HTTP request in the code, and then writes the [Mermaid](https://mermaid.js.org)
   diagram itself. Select a box or an arrow to open the code behind it.
8. **Review.** Ruff, Bandit and Semgrep scan copies of the files. Then a model reads the most important files in groups of
   linked files, looking for wrong behaviour and for security problems.
9. **Chat.** For each question, both searches are merged, and the code that calls or is called by the best results is
   added. The model sees only those excerpts.

Tabs open as soon as their part is ready, so you can read files and chat while the overview and the diagram are being
made. If a step fails or the budget runs out, you keep the rest, and the page says what is missing.

The same commit is not analysed twice. Results are stored in `data/` on your computer.

### Why you can check the answers

- Every statement in the overview and chat links to a file, usually with line numbers. Links to files or lines that do
  not exist are removed. A statement left without a link is dropped.
- A chat answer may only cite lines the model was shown. Without a valid citation, the chat says that the code does not
  show an answer.
- Every arrow in the diagram has at least one line of code behind it, listed under the diagram. A solid arrow is stated by
  the code. A dashed arrow was matched by name only, so it is likely but not certain.
- Every review finding quotes lines of code. RepoLens compares each quoted line with the file, and drops the finding if one
  character differs or the line number is wrong.
- This proves that the place exists, not that the statement about it is right. Read the lines before relying on it.
- Review findings are marked "not verified yet". They come from reading the code, not from running it, and **many of them
  can be wrong**. Phase 6 adds a second model that checks each one.

### How repository text is handled

- It is marked as untrusted data in every prompt, and the models have no tools, so text in a repository cannot make them
  run anything.
- Keys and passwords are hidden before anything is stored or sent to a model. Without Gitleaks, only well-known key formats
  are recognised.
- The scanners only read files. They get copies with made-up names, a minimal environment without your keys, and orders to
  ignore the settings and "ignore this line" comments of the repository, so a repository cannot switch them off.
- Model output is shown without HTML, links or images. Diagram labels are escaped, and the finished drawing is sanitized.

### The model router

Each job, such as writing the overview or chatting, has a first-choice model and backups, listed in `config.yaml`. The
router:

- stays inside each provider's per-minute and daily limits, and remembers daily use after a restart
- waits when a provider asks it to, and moves to the next model when one fails, times out or runs out of quota
- pauses a failing model for ten minutes instead of waiting for it again and again
- makes models answer in a fixed JSON format where that is supported, checks every answer, and asks once to correct a bad one
- never asks the same question twice, because answers are cached
- stops at 40 model calls or 10 minutes per repository; chat questions and embeddings are counted separately

See it work with your own keys:

```
python scripts/try_router.py
```

### Known limits

- Calls on objects of unknown type are matched by name only and marked as uncertain.
- The diagram shows the main parts, not everything. Its names and the words on its arrows are written by a model and are not
  checked, only the arrows are.
- Gitleaks also guesses from names such as `token`, so it sometimes hides harmless code. That part of the line then reads
  `[hidden secret]` in the review and the chat.
- The review covers up to seven groups of files, about 80,000 tokens, most important first. The page lists the files that were
  not read. Tests are not reviewed.
- Routes defined by file location, such as in Next.js, are not detected.
- With Gemini embeddings, only the 300 most important pieces are searchable by meaning, to save daily quota. Word search
  covers everything.
- Free models can be slow or unavailable. When the first-choice models do not respond, the
  overview, the diagram and the review take a few minutes.

## Tests

The tests need no API keys.

```
python -m pytest
npm --prefix frontend test
```

## Project layout

| Path | Contents |
|---|---|
| `config.yaml` | Models, roles, rate limits and budgets |
| `backend/repolens/` | FastAPI backend |
| `backend/tests/` | Backend tests |
| `frontend/` | React interface |
| `scripts/` | Provider check, router demo and development server |

## Built with

Python, FastAPI, Pydantic, LangGraph, SQLite, ChromaDB, Tree-sitter and NetworkX on the backend; React, Vite, Tailwind CSS,
Mermaid and DOMPurify on the frontend; Ruff, Bandit, Semgrep and Gitleaks as code scanners.
