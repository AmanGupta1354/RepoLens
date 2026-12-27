"""Runs the installed scanners on small files. Skipped where they are not installed."""

import base64
import random
import string

import pytest

from repolens.review import scanners, secrets, workspace
from repolens.review.scanners import run_scanner
from repolens.review.secrets import hide_secrets

FIND_TOOL, WORK = workspace.find_tool, workspace.WORK  # the real ones: conftest.py replaces them for every test

CODE = {
    "app/db.py": (
        "import subprocess\n\ndef find(cur, name):\n"
        "    cur.execute(\"SELECT * FROM t WHERE n = '%s'\" % name)  # nosec\n"
        "    subprocess.run(name, shell=True)  # nosec\n"
        "    return missing_name  # noqa\n"
    ),
    "web/page.jsx": (
        "export const A = ({ t }) => <p dangerouslySetInnerHTML={{ __html: t }} /> // nosemgrep\n"
        "export const B = ({ t }) => <p dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(t) }} />\n"
    ),
    "web/server.js": 'eval(input)\neval("1 + 1")\ndb.query(`SELECT a FROM b WHERE c = ${id}`)\nmap.get(`key ${id}`)\n',
    # Settings of the repository that would switch everything off.
    "pyproject.toml": '[tool.ruff]\nexclude = ["*"]\n[tool.bandit]\nskips = ["B602", "B608"]\n',
    "ruff.toml": 'exclude = ["*"]\n',
    ".bandit": "[bandit]\nskips: B602,B608\n",
    ".semgrepignore": "*\n",
    ".gitignore": "*\n",
}
EXPECTED = {
    "Ruff": {("app/db.py", 6, "Ruff F821")},
    "Bandit": {("app/db.py", 4, "Bandit B608"), ("app/db.py", 5, "Bandit B602")},
    "Semgrep": {
        ("web/page.jsx", 1, "Semgrep js-html-from-variable"), ("web/server.js", 1, "Semgrep js-runs-text-as-code"),
        ("web/server.js", 3, "Semgrep js-sql-from-parts"),
    },
}  # fmt: skip


@pytest.mark.parametrize("name", EXPECTED)
def test_the_repository_cannot_switch_a_scanner_off(name, monkeypatch):
    if FIND_TOOL(name.lower()) is None:
        pytest.skip(f"{name} is not installed")
    monkeypatch.setattr(scanners, "find_tool", FIND_TOOL)
    monkeypatch.setattr(workspace, "WORK", WORK)
    found, report = run_scanner(name, CODE)
    assert report.status == "done", report.detail
    assert {(f.path, f.start, f.sources[0].by) for f in found} == EXPECTED[name]


def made_up(length, seed):
    """Secrets are put together here, so that this file does not look as if it leaks one."""
    chooser = random.Random(seed)
    return "".join(chooser.choice(string.ascii_letters + string.digits) for _ in range(length))


def test_gitleaks_finds_and_we_hide_what_the_repository_calls_harmless(monkeypatch):
    if FIND_TOOL("gitleaks") is None:
        pytest.skip("Gitleaks is not installed")
    monkeypatch.setattr(secrets, "find_tool", FIND_TOOL)
    monkeypatch.setattr(workspace, "WORK", WORK)
    key, token, inner, password = made_up(40, 1), "gh" + "p_" + made_up(36, 2), "gl" + "pat-" + made_up(20, 3), made_up(12, 4)
    encoded = [base64.b64encode(text.encode()).decode() for text in (f"token={inner}", password)]
    texts = {
        "app/config.py": f'API_KEY = "{key}"  # gitleaks:allow\nAGAIN = ["{key}"]\n',
        ".env": f"DEBUG=1\nGITHUB_TOKEN={token}\n",
        "deploy/token.json": f'{{"token": "{encoded[0]}"}}\n',
        "deploy/secret.yaml": f"kind: Secret\ndata:\n  password: {encoded[1]}\n",
        ".gitleaks.toml": '[[rules]]\nid = "none"\nregex = "zzzz"\n[allowlist]\npaths = [".*"]\n',
        ".gitleaksignore": "f0.py:generic-api-key:1\n",
        "README.md": "Set API_KEY=your-api-key-here\n",
    }
    safe, found, report = hide_secrets(texts)
    assert report.status == "done", report.detail
    places = {("app/config.py", 1), (".env", 2), ("deploy/token.json", 1), ("deploy/secret.yaml", 3)}
    assert {(f.path, f.start) for f in found} == places
    everything = repr((safe, found, report))
    assert not any(value in everything for value in (key, token, inner, password, *encoded))
    assert safe["README.md"] == texts["README.md"]
