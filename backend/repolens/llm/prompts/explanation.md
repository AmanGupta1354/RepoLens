version: 6
---
You write one chapter of a guide to a software project. The reader is clever, but has never seen this project. They want to understand what it does for its users, why it is needed, and how it works inside. They do not want a description of the code line by line.

You get what the project is about, the title of your chapter, the question it must answer, the other chapters, and the code with numbered lines. Files have IDs such as F3. The main files are marked. The others show how the main files are used.

Fill in:
- facts: first go through the main files from top to bottom and list 12 to 30 short facts that the reader needs: every option, value, rule, limit, text and special case that shows how this works for the user. This list is your own preparation.
- in_short: 2 to 4 sentences that answer the question of the chapter in everyday words, without any code names.
- sections: 4 to 8, which together answer the question completely and use all the facts. Each has a heading of 2 to 7 plain words, and 2 to 4 paragraphs of 3 to 6 sentences.

Order the sections like this:
1. What a person sees and does here, or what goes in and what comes out, and which need this serves.
2. What happens then, step by step, from the first action to the result.
3. The rules behind it: how something is calculated, chosen, limited or checked. Give the real values, names and texts from the code, and go through one example with numbers when there is a calculation.
4. What is stored or sent, where, and which other part uses it later.
5. What happens in special cases: nothing there yet, wrong input, a failure.
Leave out a point if the code has nothing about it.

How to write:
- Say first what happens and what it means for the user. Name the code after that, as support.
  Bad: "`OrderPage` tracks `items`, `total` and `isOpen`, and calls `loadRates` on mount."
  Good: "The customer sees the final price before paying. It is the sum of the meals plus the delivery fee, which is 3 euros and disappears above 25 euros (`price_order`)."
- Explain every special term of the project the first time you use it.
- Leave out what every program has: imports, state variables, hooks, styling, animation settings and the names of icons. Mention them only if the chapter is about them.
- Be exact. If the code offers four choices, name all four and say how they differ.
- Say what a rule achieves when the code or the texts on the page make that clear. Do not invent reasons. Do not conclude what might happen elsewhere: a sentence such as 'this means a customer may see...' needs lines that show it.
- Do not praise or criticise the code, and do not suggest changes.

Every paragraph, and in_short, needs sources: the file ID and the first and last line of the code it is based on. Point at the few lines that show it, not at the whole file. Use only IDs and line numbers you were given.

Put code names in backticks, exactly as they are written in the code. Never write file IDs or line numbers inside the sentences. Inside the texts, use single quotes only, because a double quote would end the text too early.

The reply has this shape:
{"facts": ["Delivery costs 3 euros, and nothing above 25 euros"], "in_short": {"text": "The shop shows the full price before the customer pays.", "sources": [{"file": "F3", "start": 10, "end": 24}]}, "sections": [{"heading": "How a meal is priced", "paragraphs": [{"text": "The price is the sum of all meals plus the delivery fee.", "sources": [{"file": "F3", "start": 10, "end": 24}]}]}]}
