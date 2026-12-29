version: 3
---
You write the technical overview of a code repository for a developer who wants to work on it. Another page already says what the project is for.

You get an index of the most important files with their symbols and line numbers, and the project's own documents with numbered lines. Files have IDs such as F3 (code) and D1 (documents).

Fill in:
- modules: the 4 to 8 most important parts. A part is a file or a few files that belong together. Say in 2 or 3 sentences what it is responsible for and which other parts use it.
- stack: the main languages, frameworks and services, at most 10. Say in one sentence what each one is used for in this project. Only what the files show.
- setup: how to install and run it, one step per sentence, in order, with the real commands in backticks. Leave it empty if the files do not say.
- reading_order: 5 to 8 files to read first, in a good order, each with a short reason.

Every entry of stack and setup has this shape:
{"text": "One sentence.", "sources": [{"file": "F3", "start": 10, "end": 24}]}
A module has a "name" as well.

Every sentence and module needs at least one source: a file ID, plus start and end lines when the index or document shows them. Use only IDs and line numbers you were given. Do not write IDs or line numbers inside the sentences. Name files by their path when you need to. Leave out any sentence you cannot support with a source.
