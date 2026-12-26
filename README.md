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
| 1 | Safe download, code parsing, dependency graph, file tree | Planned |
| 2 | LLM router with rate limits, fallbacks and caching | Planned |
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

This sends one tiny request to each configured model and reports which ones answer.

**4. Start the app**

```
python scripts/dev.py
```

Open http://localhost:5173. Press Ctrl+C to stop.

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
| `scripts/` | Provider check and development server |

## Built with

Python, FastAPI and Pydantic on the backend; React, Vite and Tailwind CSS on the frontend.
