"""The answer keys and the saved results, as files.

A key says which bugs a repository has and which file answers each chat question. A result says what RepoLens
found, and how a person judged each finding. Both can name bugs, so both stay under eval/expected/, and
nothing that RepoLens sends to a model is ever read from there.
"""

from pathlib import Path

from pydantic import BaseModel

EVAL = Path(__file__).resolve().parent
KEYS = EVAL / "expected"
RESULTS = KEYS / "results"
FIXTURES = EVAL / "fixtures"


class Place(BaseModel):
    path: str
    line: int
    code: str  # the text of that line, so that a wrong line number is noticed


class Bug(BaseModel):
    id: str
    what: str
    places: list[Place]  # where a reviewer can point to it


class Question(BaseModel):
    question: str
    files: list[str]  # any of these answers it. Empty: the code has no answer


class Key(BaseModel):
    name: str
    about: str
    url: str
    commit: str = ""  # empty for a fixture, which is a folder here
    bugs: list[Bug]
    questions: list[Question]


class Judged(BaseModel):
    """One finding, and what a person says about it after reading the code."""

    id: str
    label: str
    verified: bool
    kind: str
    severity: str
    path: str
    start: int
    end: int
    title: str
    explanation: str
    found_by: list[str]
    second_model: str  # its verdict and reason
    judgement: str = ""  # filled in by hand: the id of a planted bug, "real" or "wrong"
    why: str = ""  # filled in by hand


class Answer(BaseModel):
    question: str
    answered: bool
    cited: list[str]
    model: str


class Result(BaseModel):
    name: str
    commit: str
    date: str
    status: str
    problems: list[str]  # stages that did not finish, in their own words
    code_files: int
    code_lines: int
    seconds: float
    calls: int
    tokens: int
    models: dict[str, dict[str, int]]  # role -> model -> answers
    findings: list[Judged]
    answers: list[Answer]


def load_keys() -> dict[str, Key]:
    keys = [Key.model_validate_json(path.read_text(encoding="utf-8")) for path in sorted(KEYS.glob("*.json"))]
    return {key.name: key for key in keys}


def check_key(key: Key, texts: dict[str, str]) -> None:
    """Stop if the key does not fit the code, because every score would then be wrong."""
    for bug in key.bugs:
        for place in bug.places:
            lines = texts.get(place.path, "").split("\n")
            if not 1 <= place.line <= len(lines) or lines[place.line - 1].strip() != place.code:
                raise ValueError(f"{key.name}: {bug.id} is not at {place.path}:{place.line}")
    for question in key.questions:
        for path in question.files:
            if path not in texts:
                raise ValueError(f"{key.name}: there is no file {path} for '{question.question}'")


def result_file(name: str) -> Path:
    return RESULTS / f"{name}.json"


def save_result(result: Result) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    result_file(result.name).write_text(result.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")


def load_results(names: list[str]) -> dict[str, Result]:
    found = [result_file(name) for name in names if result_file(name).exists()]
    return {path.stem: Result.model_validate_json(path.read_text(encoding="utf-8")) for path in found}
