"""Runs the installed scanners on small files. Skipped where they are not installed."""

import pytest

from repolens.review import scanners, workspace
from repolens.review.scanners import run_scanner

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
