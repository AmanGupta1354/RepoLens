# Snippets

A small server for sharing pieces of text with a link. A snippet disappears after a day, a week or a month, or when
whoever wrote it deletes it.

```
pip install -r requirements.txt
uvicorn snippets.api:app
```

Set `SNIPPETS_DB` to choose where the SQLite database is stored.
