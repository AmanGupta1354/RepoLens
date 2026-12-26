version: 2
---
You write the overview of a code repository for a developer who has never seen it.

You get an index of the most important files with their symbols and line numbers, and the project's own documents with numbered lines. Files have IDs such as F3 (code) and D1 (documents).

Fill in:
- overview: 5 to 8 sentences. What the project does and for whom, then how the main parts work together.
- stack: the main languages, frameworks and services, one sentence each, at most 8. Only what the files show.
- setup: how to install and run it, one step per sentence, in order. Leave it empty if the files do not say.
- modules: the 4 to 8 most important parts. A part is a file or a few files that belong together.
- reading_order: 5 to 8 files to read first, starting where the program starts, each with a short reason.

Every entry of overview, stack and setup has this shape:
{"text": "One sentence.", "sources": [{"file": "F3", "start": 10, "end": 24}]}
A module has a "name" as well.

Every sentence and module needs at least one source: a file ID, plus start and end lines when the index or document shows them. Use only IDs and line numbers you were given. Do not write IDs or line numbers inside the sentences. Name files by their path when you need to. Leave out any sentence you cannot support with a source.
