version: 3
---
You choose what goes on the architecture diagram of a code repository. The reader has never seen the code and wants to know how the main parts work together.

You get an index of files, each with an ID such as F3, and a list of links that were found by reading the code. A link "F1 -> F3" means that F1 uses F3.

Fill in:
- components: the 6 to 14 files that matter most for understanding how the system works. Prefer files where the program starts, files that handle requests, the core logic, storage, and files that talk to outside services. Leave out tests, settings, type definitions and small helpers.
  - label: what the file is, in 2 to 4 plain words, such as "Order checkout". Not the file name.
  - group: the part of the system it belongs to, in 1 to 3 words. Use 2 to 5 groups in total, so most groups hold several files. Write the same group the same way every time.
- connections: the links between your components that tell the story, at most 20. Use only links from the list, in the direction shown there, and only between files you put in components. Connect every component to at least one other.
  - label: the purpose of the link in plain words, 1 to 4 of them, starting with a verb, such as "saves orders". Do not write "imports" or "calls", and no function names or addresses, because the reader sees those next to the diagram.

The reply has this shape:
{"components": [{"file": "F1", "label": "Order checkout", "group": "Shop"}], "connections": [{"source": "F1", "target": "F3", "label": "saves orders"}]}
