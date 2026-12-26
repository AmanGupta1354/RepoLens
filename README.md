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
| 3 | Search, summary and chat | Planned |
| 4 | Architecture diagram | Planned |
| 5 | Scanners, code review and evidence checks | Planned |
| 6 | Independent verifier | Planned |
| 7 | Interface polish and Markdown export | Planned |
| 8 | Evaluation | Planned |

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

**2. Add your keys**

Create a file named `.env` in the project folder. Git ignores it, so it stays on your computer.

```
NVIDIA_API_KEY=
GEMINI_API_KEY=
GROQ_API_KEY=
```

Free keys: [NVIDIA](https://build.nvidia.com), [Gemini](https://aistudio.google.com/apikey),
[Groq](https://console.groq.com/keys).

**3. Check the keys and models**

```
python scripts/check_providers.py
```

This sends one tiny request to each configured model and reports which ones answer. It can take up to 90 seconds,
because some free models are slow.

**4. Start the app**

```
python scripts/dev.py
```

Open http://localhost:5173. Press Ctrl+C to stop.

## What it does today

Downloading, parsing and ranking use no AI models, so the page works without any keys.

1. **Download.** Accepts only `https://github.com/owner/repo`. Files are read straight from Git's storage and never
   checked out, so hooks, submodules and symlinks in the repository have no effect. Limits: 100 MB, 3,000 readable
   files and 1 MB per file. Vendored, generated, minified, binary and lock files are skipped, with the reason shown.
2. **Parse.** [Tree-sitter](https://tree-sitter.github.io) finds functions, classes, imports, calls and HTTP routes
   in Python, JavaScript, TypeScript, JSX and TSX, with exact line numbers.
3. **Connect and rank.** Imports, calls and frontend-to-backend requests become a graph. PageRank orders the files,
   with boosts for entry points, HTTP handlers and security-sensitive code.

The same commit is not analysed twice. Results are stored in `data/` on your computer.

Behind the page, the **model router** is ready for the AI features that come next. Each job, such as reviewing or
chatting, has a first-choice model and backups, listed in `config.yaml`. The router:

- stays inside each provider's per-minute and daily limits, and remembers daily use after a restart
- waits when a provider asks it to, and moves to the next model when one fails, times out or runs out of quota
- pauses a failing model for ten minutes instead of waiting for it again and again
- checks every structured answer, and asks the model once to correct a bad one
- never asks the same question twice, because answers are cached
- stops at 40 model calls per repository

See it work with your own keys:

```
python scripts/try_router.py
```

Known limits: calls on objects of unknown type are matched by name only and marked as uncertain, and routes defined by
file location (such as in Next.js) are not detected.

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

Python, FastAPI, Pydantic, LangGraph, SQLite, Tree-sitter and NetworkX on the backend; React, Vite and Tailwind CSS on
the frontend.
