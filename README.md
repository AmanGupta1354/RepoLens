# RepoLens

Paste a public GitHub URL and understand the project: what it does, which problem it solves and how it works, explained in
chapters with links to the code. You also get an architecture diagram, a code review with evidence, and a chatbot that answers
with file and line references.

RepoLens runs on free LLM tiers and only ever **reads** code. It never runs a repository's code or installs its
dependencies.

> **Public repositories only:** free LLM providers may use submitted code.

![The report of a repository: the contents on the left, the summary of what the project does in the middle, and the chat on the right](docs/screenshot.jpg)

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
| 6 | A second model that tries to disprove each finding | Done |
| 7 | Detailed explanation, page index and a question bar on every page | Done |
| 8 | Start page, report to download, keyboard and accessibility checks | Done |
| 9 | Evaluation on repositories with known bugs | Done |
| 10 | New interface: start page, live progress, report with chat beside it, cancel | Done |
| 11 | Explanation by purpose: what the project does, why and how. Contents beside every page | Done |
| 12 | The report as a designed PDF | Done |
| 13 | Accounts: sign in, sign out and a daily limit for each account | Done |
| 14 | One Docker image with everything in it | Done |

## Run it with Docker

This is the quickest way. The image [amangupta1354/repolens](https://hub.docker.com/r/amangupta1354/repolens) has everything in it,
also the code scanners. You need no Python, no Node.js and not this repository, only
[Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine on Linux). It works on Windows, Linux and
Macs, with Intel, AMD and ARM processors.

**1. Get your own free keys**

[NVIDIA](https://build.nvidia.com), [Gemini](https://aistudio.google.com/apikey) and [Groq](https://console.groq.com/keys).
The image has no keys in it, so everybody uses their own.

**2. Put them in a file named `.env`**

Make a new folder, and in it a file named exactly `.env`:

```
NVIDIA_API_KEY=your key
GEMINI_API_KEY=your key
GROQ_API_KEY=your key
```

In Notepad, choose "All files" as the type when you save it. Otherwise it becomes `.env.txt`.

**3. Start RepoLens**

Start Docker Desktop, open a terminal in that folder and run this. The first time it downloads the image, about 400 MB.

```
docker run -d --name repolens -p 127.0.0.1:8010:8010 -v ./.env:/app/.env:ro -v repolens-data:/app/data amangupta1354/repolens
```

**4. Open http://localhost:8010** and create an account. It is stored on your computer only.

| To | Run |
|---|---|
| stop it | `docker stop repolens` |
| start it again | `docker start repolens` |
| see what it is doing | `docker logs repolens` |
| get a new version | `docker pull amangupta1354/repolens`, then `docker rm -f repolens`, then the command of step 3 |

- **Your accounts and reports** are in the volume `repolens-data`. They stay when you stop, remove or update the container. Only
  `docker volume rm repolens-data` deletes them.
- **The start page says that keys are missing?** Docker makes an empty folder named `.env` when it does not find the file. Run
  `docker rm -f repolens`, delete that folder, create the file and do step 3 again. After a change in `.env`, run
  `docker restart repolens`.
- **Port 8010 is in use?** Change the first number only, for example `127.0.0.1:8020:8010`, and open http://localhost:8020.
- Keep `127.0.0.1` in the command. RepoLens is made for your own computer and not for a public website.

## Setup without Docker

This is for working on the code. You need Python 3.11 or newer, Node.js 22 or newer, and Git.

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

Open http://localhost:5174. The start page says if a key is missing. Press Ctrl+C to stop.

Create an account to start your first analysis. It is stored in `data/` on your computer and nowhere else. If you used RepoLens
before it had accounts, the first account gets the reports and questions that are already there.

If another program already uses a port, choose others:

```
python scripts/dev.py --port 5180 --api-port 8020
```

## What it does today

Steps 1 to 5 and the scanners in step 9 use no AI models. Without any keys you still get the list of files, the ranking and the
scanner reports.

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
6. **Notes.** A fast model describes each important file in one sentence.
7. **Architecture.** A model picks the files that matter most and suggests how they connect. RepoLens keeps an arrow only
   if it found that import, call or HTTP request in the code, and then writes the [Mermaid](https://mermaid.js.org)
   diagram itself. Select a box or an arrow to open the code behind it.
8. **Explanation.** RepoLens collects the project's own words: its documents, and the sentences on its pages and in its messages.
   From these, a model plans up to seven chapters by what people do with the project, and not by its folders. For each chapter,
   a model gets the real code of its files and first lists the facts in it. Then it explains what happens, by which rules, with
   the real values, and what is stored.
9. **Summary.** It is written after the chapters and from them: what the project is, which problem it solves, what you can do with
   it, how one typical use runs from beginning to end, the ideas behind it, and its limits. If the repository does not name the
   problem itself, the page says that the model concluded it. A second call adds the main parts, the tools, the setup steps and a
   reading order.
10. **Review.** Ruff, Bandit and Semgrep scan copies of the files. Then a model reads the most important files in groups of
   linked files. For each function it must first write down what the function should do and what its lines really do, and it
   reports the differences. The most important groups are read twice, the second time by following one example through each
   function.
11. **Second check.** Another model gets each finding and the code around it, including the functions that call it, and tries
   to disprove it. It never sees the first model's explanation, because that would lead it to agree.
12. **Chat.** For each question, both searches are merged, and the code that calls or is called by the best results is
   added. The model also gets the purpose of the project and the statements of the summary and the explanation that fit the
   question. So it can also answer what the project is for. It sees nothing else.
13. **Report.** "Download PDF" gives a finished analysis as a document to read or print: a cover that draws the files of the
   repository as a map, clickable contents, the summary, the diagram, the explanation, the findings and the file notes. No model
   is asked for it: our code draws the stored results. The sentences have no file names in them. Small numbers lead to a list of
   sources at the end, and from there to the exact lines on GitHub, at the commit that was read. Chat answers are not included.

### The pages

- **Start page.** Takes the address of a repository. "Sample report" opens a real analysis of RepoLens itself, saved as files, so
  it works without keys. Its chat is switched off.
- **Progress page.** Shows the six steps live. The cards show real files of the repository, but not which file is being read at
  that moment, because the backend reports progress per step. You can cancel, or read the explanation and the summary as soon as they are
  ready. Otherwise the report opens by itself.
- **Report.** The tabs Summary, Architecture, Explanation, Review and Files are in the middle. The contents of the open tab are on
  the left: a click jumps to that section, and the section you are reading is marked. The chat is on the right. Selecting a citation
  opens the code at the cited lines. The Files tab lists all files with the number of findings in each. On small screens the
  contents and the chat open as drawers.

- **Account.** Shows what you have used today and lists your reports. "Sign out" is there too. The start page and the sample
  report need no account.
- **Themes.** The switch in the header has three places: light, eclipse and dark. The choice is remembered in your browser, and dark
  is the first one. Text has at least the contrast that WCAG AA asks for in all three.

If a step fails or the budget runs out, you keep the rest, and the page says what is missing.

The same commit is not analysed twice. Results are stored in `data/` on your computer.

### Accounts and limits

All accounts share the same free AI models, so each one may start 3 new analyses and ask 30 questions a day. You can change both
numbers at the end of `config.yaml`. The day begins at midnight UTC. Opening a report that already exists is free, and an analysis
that failed does not count.

- Anyone with an account can open a report if they have its link. The questions in the chat are only shown to the account that
  asked them.
- RepoLens sends no emails. Instead you get a recovery code when you create the account. It is shown once, and with it you can set a
  new password.
- Passwords are stored as scrypt hashes, the recovery code and the sign-in token as SHA-256 hashes. The sign-in lasts 30 days, in a
  cookie that scripts and other websites cannot use. After five wrong tries, an email address has to wait 15 minutes.

### Why you can check the answers

- Every statement in the overview and chat links to a file, usually with line numbers. Links to files or lines that do
  not exist are removed. A statement left without a link is dropped.
- Every paragraph of the explanation must cite lines that the model was shown, and may only use code names that appear there.
  Other paragraphs are dropped.
- A chat answer may only cite lines the model was shown, or the lines behind a checked statement it was given. Without a valid
  citation, the chat says that the code does not show an answer.
- Every arrow in the diagram has at least one line of code behind it, listed under the diagram. A solid arrow is stated by
  the code. A dashed arrow was matched by name only, so it is likely but not certain.
- Every review finding quotes lines of code. RepoLens compares each quoted line with the file, and drops the finding if one
  character differs or the line number is wrong.
- This proves that the place exists, not that the statement about it is right. Read the lines before relying on it.
- Review findings come from reading the code, not from running it, so each one is labelled "Not tested". The second model sorts
  them:

  | Shown as | Meaning |
  |---|---|
  | Likely problems | The second model followed an input through the code and could not disprove the finding |
  | Not verified | It could not decide, or no second model was available |
  | Design notes | A judgement, so there is nothing to disprove |
  | Rejected | The second model disproved it. Hidden at first, with the reason |

- The second model must also point at real lines, or its answer does not count. A model never checks its own finding.
- **Two models can agree and both be wrong.** "Likely" is not proof.

### How repository text is handled

- It is marked as untrusted data in every prompt, and the models have no tools, so text in a repository cannot make them
  run anything.
- Keys and passwords are hidden before anything is stored or sent to a model. Without Gitleaks, only well-known key formats
  are recognised.
- The scanners only read files. They get copies with made-up names, a minimal environment without your keys, and orders to
  ignore the settings and "ignore this line" comments of the repository, so a repository cannot switch them off.
- Model output is shown without HTML, links or images. Diagram labels are escaped, and the finished drawing is sanitized.
- In the PDF, all text is escaped before it is drawn, so a model's text cannot add links, images or headings. Every link in it is
  made by our code and leads to the analysed commit on GitHub or to another page of the PDF.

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

- Email addresses are not checked, so one person can create several accounts and get the daily limit several times. This is enough
  among people who trust each other, but not for a public website.
- Calls on objects of unknown type are matched by name only and marked as uncertain.
- The diagram shows the main parts, not everything. Its names and the words on its arrows are written by a model and are not
  checked, only the arrows are.
- The explanation covers the files on the diagram. Large files are cut to fit, and each topic says how many of its files are
  described. In a small check, 21 random paragraphs were compared with their code: all were right, but two had a sentence that went
  beyond the cited lines.
- Gitleaks also guesses from names such as `token`, so it sometimes hides harmless code. That part of the line then reads
  `[hidden secret]` in the review and the chat.
- The review covers up to twelve groups of files, about 95,000 tokens, most important first. The page lists the files that were
  not read, and those of which only the beginning was read. Tests are not reviewed.
- The second check is not reliable enough to trust blindly. In a test with 42 findings labelled by hand, it rejected about 7 in 10
  false alarms and accepted 4 or 5 of the 26. It kept 14 of 16 real bugs, and in one round it rejected a real one. Most of
  those bugs were planted, so expect worse on real code.
- On larger repositories the 40 calls can run out before every finding is checked. The rest is marked as not verified.
- The model calls and tokens on the page and in the report are only the new ones. Answers from the cache are not counted.
- Accessibility was checked with [axe](https://github.com/dequelabs/axe-core) and with the keyboard, but not with a screen reader.
- Routes defined by file location, such as in Next.js, are not detected.
- With Gemini embeddings, only the 300 most important pieces are searchable by meaning, to save daily quota. Word search
  covers everything.
- Free models can be slow or unavailable. When the first-choice models do not respond, the
  overview, the diagram, the explanation, the review and the second check take a few minutes. Failed requests count towards the 40
  calls, so on a bad day fewer groups get their second look.

## How good is it?

Measured on 27 December 2026 on four small test repositories and one real project. Three of the small ones have five planted bugs
each, and the fourth has none. The real project has 10,162 lines and two known bugs, and nothing in RepoLens was tuned on it.

| | Test repositories | Real project |
|---|---|---|
| Findings that are right | 11 of 14 (79%) | 1 of 5 (20%) |
| Known bugs found | 10 of 15 (67%) | **0 of 2** |
| Time | 1 to 4 minutes each | 5 min 25 s |
| Model calls and tokens | 9 to 22 calls, 37,000 to 73,000 tokens | 39 calls, 654,000 tokens |

- **On real code, treat the review as a list of places to look at, not as a list of bugs.** Most of its findings were false alarms,
  and it read both files with a known bug without noticing it.
- The second model helps on real code: it rejected three findings, and all three were false alarms. Of the findings it agreed with,
  1 of 3 was right. On the test repositories it wrongly rejected one real bug.
- The chat cited the right file for 17 of 20 questions (85%). The other three times it said that the code shows no answer, although
  it does. It also said so for the two questions that really have no answer.
- The numbers are small, so another run can differ. A single reader judged the findings, and some are close calls.

The review was rewritten after a first measurement, because it had missed both bugs of the real project. The new version finds more
bugs that were planted in copies of two other real projects, before the second check: 11 of 26 instead of 7. Those bugs were also
used to choose the new version, so that comparison is not neutral. The measurement above shows no gain:

| | Test repositories: right, bugs found | Real project: right, bugs found |
|---|---|---|
| First version | 11 of 13, 10 of 15 | 2 of 7, 0 of 2 |
| New version, first run | | 1 of 7, 0 of 2 |
| New version, second run | 11 of 14, 10 of 15 | 1 of 5, 0 of 2 |

In the first run of the new version, refused requests used up the 40 calls, so no finding was checked by the second model. The review
now keeps calls for that. The test repositories were measured before this last change, which matters only for larger projects. The
result of that run is in `eval/expected/results/earlier/`.

[All results](eval/RESULTS.md) are written by a script. The answer keys and the reason for every judgement are in `eval/expected/`.
To repeat the measurement, which uses real quota, delete `eval/expected/results/` and run:

```
python eval/run_eval.py
```

Then read the code behind each finding, fill in `judgement` and `why` in the result files, and run it again with `--score`.

## Tests

The tests need no API keys.

```
python -m pytest
npm --prefix frontend test
```

## Project layout

| Path | Contents |
|---|---|
| `config.yaml` | Models, roles, rate limits, budgets and the limits of an account |
| `backend/repolens/` | FastAPI backend |
| `backend/tests/` | Backend tests |
| `frontend/` | React interface, in JavaScript |
| `Dockerfile`, `.dockerignore` | The Docker image, and the list of what may get into it |
| `scripts/` | Provider check, router demo, development server and the export of the sample report |
| `eval/` | Test repositories, answer keys, results and the script that measures them |

## Built with

Python, FastAPI, Pydantic, LangGraph, SQLite, ChromaDB, Tree-sitter, NetworkX and ReportLab on the backend; React, React Router, Vite,
plain CSS, Mermaid and DOMPurify on the frontend; Ruff, Bandit, Semgrep and Gitleaks as code scanners.
