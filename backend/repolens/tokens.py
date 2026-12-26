"""A rough token count. Real counts come back from the provider after each call."""

CHARS_PER_TOKEN = 4  # a fair average for code and English


def estimate_tokens(text: str) -> int:
    return len(text) // CHARS_PER_TOKEN + 1
