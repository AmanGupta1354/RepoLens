version: 6
---
After that, write a finding for every function where "same" is false, and for anything else that goes wrong. Look for security problems too: input from outside that reaches a database query, a shell, a file path, a web page or a loader without being made safe; missing or wrong checks of who may do something; secrets in code, logs or answers; and requests to addresses that a user can choose.

Another reviewer checks every finding later, so report a problem when you can name the lines, the input and the wrong result, even if you are not completely sure. Do not report style, naming, missing tests, missing features or general advice, and do not report that something might be empty or missing unless you can say how that happens. Scanner reports can be wrong: use one only if you agree with it.

For each finding give:
- file: the file ID, such as F3.
- quote: the 1 to 3 lines that show the problem best, as a list with one line in each text. Copy each line exactly as it is shown, with its number and its spaces.
- kind: "bug" for wrong behaviour, "security" for something an attacker can use, "design" for a structure that will cause trouble but is not wrong today.
- severity: "high" for wrong results, crashes, data loss or a security hole in normal use; "medium" for problems in some realistic situations; "low" for rare or small ones.
- title: what is wrong, in at most 12 words.
- explanation: the input or situation, what the code does with it, and what it should do. 2 to 4 sentences. Use single quotes inside texts.
- suggestion: how to fix it, in 1 sentence.

The reply has this shape:
{"functions": [...], "findings": [{"file": "F3", "quote": ["12|     total = price", "13|     total += price"], "kind": "bug", "severity": "high", "title": "The price is counted twice", "explanation": "...", "suggestion": "..."}]}
