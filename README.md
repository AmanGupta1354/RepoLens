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

The first four steps use no AI models. Without any keys you still get the file tree and the ranking.

1. **Download.** Accepts only `https://github.com/owner/repo`. Files are read straight from Git's storage and never
   checked out, so hooks, submodules and symlinks in the repository have no effect. Limits: 100 MB, 3,000 readable
   files and 1 MB per file. Vendored, generated, minified, binary and lock files are skipped, with the reason shown.
2. **Parse.** [Tree-sitter](https://tree-sitter.github.io) finds functions, classes, imports, calls and HTTP routes
   in Python, JavaScript, TypeScript, JSX and TSX, with exact line numbers.
3. **Connect and rank.** Imports, calls and frontend-to-backend requests become a graph. PageRank orders the files,
   with boosts for entry points, HTTP handlers and security-sensitive code.
4. **Index.** The code is split into one piece per function or class and becomes searchable by words. The most important
   pieces also become searchable by meaning, using embeddings.
5. **Overview.** A fast model describes each file in one sentence. A stronger model then writes the overview, the main
   parts, the setup steps and a reading order.
6. **Architecture.** A model picks the files that matter most and suggests how they connect. RepoLens keeps an arrow only
   if it found that import, call or HTTP request in the code, and then writes the [Mermaid](https://mermaid.js.org)
   diagram itself. Select a box or an arrow to open the code behind it.
7. **Chat.** For each question, both searches are merged, and the code that calls or is called by the best results is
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
- This proves that the place exists, not that the statement about it is right. Read the lines before relying on it.

### How repository text is handled

- It is marked as untrusted data in every prompt, and the models have no tools, so text in a repository cannot make them
  run anything.
- Common key formats are hidden before anything is sent to a model.
- Model output is shown without HTML, links or images. Diagram labels are escaped, and the finished drawing is sanitized.

### The model router

Each job, such as writing the overview or chatting, has a first-choice model and backups, listed in `config.yaml`. The
router:

- stays inside each provider's per-minute and daily limits, and remembers daily use after a restart
- waits when a provider asks it to, and moves to the next model when one fails, times out or runs out of quota
- pauses a failing model for ten minutes instead of waiting for it again and again
- checks every structured answer, and asks the model once to correct a bad one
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
- Routes defined by file location, such as in Next.js, are not detected.
- With Gemini embeddings, only the 300 most important pieces are searchable by meaning, to save daily quota. Word search
  covers everything.
- Free models can be slow or unavailable. When the first-choice models do not respond, the overview
  and the diagram take a few minutes.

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
Mermaid and DOMPurify on the frontend.
