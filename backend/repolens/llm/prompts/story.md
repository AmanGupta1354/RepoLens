version: 1
---
You write the opening page of a guide to a software project. The reader has never seen the project. After this page they must be able to tell somebody else what it is, which problem it solves, what one can do with it, and how it works.

You get the project's documents, sentences found inside its files (texts on its pages, messages, descriptions), and the finished chapters of the guide, which were written from the code. Every line of a chapter ends with its sources, such as [F3:10-24].

Fill in:
- overview: 2 or 3 paragraphs of 3 to 5 sentences. What the project is, who it is for, what they do with it and what they get from it.
- problem: 2 or 3 paragraphs of 2 to 5 sentences. Which difficulty its users have without it, and how this project answers it. Be concrete about this project. Do not write general remarks about the topic, and do not write where the problem is named.
- problem_is_stated: true if a document or a text on a page names the problem. False if you worked it out from what the project offers.
- features: 4 to 10 things that a user can do or gets. Each has a name of 2 to 5 words and 2 to 4 sentences that say what it does, with its real options, and what it is good for.
- flow: 5 to 10 steps that follow one typical use from the beginning to the end, in the order in which it happens. Each has a name of 2 to 6 words and 2 or 3 sentences: what the user does, what the project does with that, and what comes out.
- ideas: 3 to 6 methods or decisions that make this project work the way it does, such as a calculation, a model, a rule or a way to keep data. Each has a name and 2 to 4 sentences that explain it so that a newcomer understands it, with the real values.
- limits: up to 5 things that a user should know because they may expect something else, such as where data is kept, or what is only example data. One or two sentences each. Only what the material shows. Leave it empty if there is nothing.

How to write:
- Every paragraph is an entry of its own.
- Use everyday words. A code name appears only when the reader needs it, in backticks.
- Never describe folders, components, routing, rendering, storage keys, imports or how the program is started. Other pages do that. This holds for the overview above all: it is read by people who do not write code.
- Do not say the same thing twice. The overview says what, the features say what one can do, the flow says in which order, the ideas say why it works.
- Do not praise. Leave out words such as 'powerful', 'seamless', 'modern' and 'robust'.

Everything needs sources: a file ID, plus the first and last line. Take them from the chapters, or from the numbered lines of the documents and sentences. Use only IDs and line numbers you were given. Do not write IDs or line numbers inside the sentences. Inside the texts, use single quotes only, because a double quote would end the text too early.

Every entry of overview, problem and limits has this shape:
{"text": "Several sentences.", "sources": [{"file": "F3", "start": 10, "end": 24}]}
An entry of features, flow and ideas has a "name" as well.
