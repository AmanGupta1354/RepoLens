"""Loads prompt files, and wraps repository text so that it reads as data and not as instructions."""

import hashlib
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

FOLDER = Path(__file__).parent / "prompts"

# Well-known key formats. Gitleaks knows many more, but it may not be installed.
SECRETS = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----"
    r"|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\bAIza[\w-]{35}|\bgh[pousr]_\w{36,}|\bgithub_pat_\w{40,}"
    r"|\bsk-[\w-]{20,}|\bnvapi-[\w-]{20,}|\bgsk_\w{20,}|\bxox[abprs]-[\w-]{10,}|\b[sr]k_live_\w{16,}",
    re.DOTALL,
)


@dataclass(frozen=True)
class Prompt:
    version: str  # for the cache key: changes when this prompt or the shared rules change
    text: str


def read_prompt_file(name: str) -> tuple[str, str]:
    header, _, text = (FOLDER / f"{name}.md").read_text(encoding="utf-8").partition("\n---\n")
    return header.removeprefix("version:").strip(), text.strip()


@lru_cache
def load_prompt(name: str) -> Prompt:
    version, text = read_prompt_file(name)
    shared_version, rules = read_prompt_file("shared")
    return Prompt(f"{name}-{version}.{shared_version}", f"{text}\n\n{rules}")


def prompt_files_hash() -> str:
    """Part of the analysis cache key, so better prompts lead to a new analysis."""
    contents = b"".join(path.read_bytes().replace(b"\r\n", b"\n") for path in sorted(FOLDER.glob("*.md")))
    return hashlib.sha256(contents).hexdigest()


def hidden(secret: str) -> str:
    """What is shown instead of a secret. Its line count stays, so that line numbers stay right."""
    return "[hidden secret]" + "\n" * secret.count("\n")


def mask_secrets(text: str) -> str:
    return SECRETS.sub(lambda match: hidden(match.group()), text)


def wrap_untrusted(text: str) -> str:
    """Mark repository text as data.

    The tag contains a hash of the text. A repo cannot close the tag early, because it would have
    to contain its own hash. Unlike a random tag, it stays the same between runs, so caching works.
    """
    text = mask_secrets(text)
    tag = hashlib.sha256(text.encode()).hexdigest()[:12]
    return f'<repo-data id="{tag}">\n{text}\n</repo-data id="{tag}">'
