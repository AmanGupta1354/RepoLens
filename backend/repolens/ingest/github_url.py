"""Accepts https://github.com/{owner}/{repo} and nothing else."""

import re
from dataclasses import dataclass

PATTERN = re.compile(r"https://github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?")


class InvalidRepoUrl(ValueError):
    pass


@dataclass(frozen=True)
class RepoRef:
    owner: str
    name: str

    @property
    def clone_url(self) -> str:
        return f"https://github.com/{self.owner}/{self.name}.git"


def parse_github_url(url: str) -> RepoRef:
    # fullmatch, so ports, user names, extra paths, queries and other hosts all fail.
    match = PATTERN.fullmatch(url.strip())
    if not match or set(match.group(2)) == {"."}:
        raise InvalidRepoUrl("Enter a public repository address like https://github.com/owner/repo")
    return RepoRef(match.group(1), match.group(2))
