"""Scanners read copies of the files. The output of each tool is faked here; test_real_scanners.py runs them."""

import json
import os
import subprocess
import sys
import time

import pytest

from repolens.review import scanners, secrets, workspace
from repolens.review.scanners import run_scanner, run_scanners
from repolens.review.secrets import hide_secrets
from repolens.review.workspace import ScannerFailed, plain_copies, run_tool

KEY = "AKIA" + "ABCDEFGHIJKLMNOP"


@pytest.fixture
def fake_tool(monkeypatch):
    """Pretend that a tool is installed and prints this."""

    def install(module, output):
        seen = []

        def run(command, folder, **env):
            seen.append((command, {file.name: file.read_text(encoding="utf-8") for file in folder.iterdir()}))
            if isinstance(output, Exception):
                raise output
            if "--report-path" in command:
                with open(command[command.index("--report-path") + 1], "w", encoding="utf-8") as report:
                    report.write(output)
            return output

        monkeypatch.setattr(module, "find_tool", lambda name: f"/tools/{name}")
        monkeypatch.setattr(module, "run_tool", run)
        return seen

    return install


def test_copies_have_harmless_names_and_are_deleted():
    texts = {"../../evil.py": "a\n", "CON.js": "b\n", "pyproject.toml": "c\n", ".semgrepignore": "*\n", "k8s/a.YAML": "d"}
    with plain_copies(texts) as (folder, paths):
        assert list(paths) == ["f0.py", "f1.js", "f2.txt", "f3.txt", "f4.yaml"] and list(paths.values()) == list(texts)
        assert sorted(file.name for file in folder.iterdir()) == sorted(paths)
        assert (folder / "f0.py").read_bytes() == b"a\n"  # the same line endings on every system
    assert not folder.exists() and not folder.parent.exists()


def test_a_scanner_does_not_get_our_keys(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "real-secret")
    monkeypatch.setenv("PYTHONSTARTUP", "evil.py")
    with plain_copies({"a.py": "x"}) as (folder, _):
        env = json.loads(run_tool([sys.executable, "-c", "import json, os; print(json.dumps(dict(os.environ)))"], folder))
    names = {name.upper() for name in env}
    assert not names & {"NVIDIA_API_KEY", "PYTHONSTARTUP"} and "real-secret" not in json.dumps(env)
    assert env["TEMP"] == env["TMPDIR"] == str(folder.parent / "temp")  # deleted together with the copies


def test_a_failing_or_missing_program_is_explained():
    with plain_copies({"a.py": "x"}) as (folder, _):
        with pytest.raises(ScannerFailed, match="exit code 3"):
            run_tool([sys.executable, "-c", "raise SystemExit(3)"], folder)
        with pytest.raises(ScannerFailed, match="could not be started"):
            run_tool([str(folder / "nothing.exe")], folder)


def is_running(pid):
    if os.name == "nt":
        output = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in output
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_a_slow_scanner_is_stopped_with_everything_it_started(monkeypatch):
    monkeypatch.setattr(workspace, "TIMEOUT_SECONDS", 2)
    child = "import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])"
    with plain_copies({"a.py": "x"}) as (folder, _):
        note = folder.parent / "pid"
        script = f"{child}; open({str(note)!r}, 'w').write(str(p.pid)); time.sleep(60)"
        started = time.monotonic()
        with pytest.raises(ScannerFailed, match="stopped after 2 seconds"):
            run_tool([sys.executable, "-c", script], folder)
        assert time.monotonic() - started < 8
        pid = int(note.read_text())
        for _ in range(30):
            if not is_running(pid):
                break
            time.sleep(0.1)
        assert not is_running(pid)


def test_ruff_reports_become_findings(fake_tool):
    place = {"location": {"row": 2, "column": 1}, "end_location": {"row": 2, "column": 5}}
    report = {"filename": "/tmp/x/f0.py", "code": "F821", "message": "Undefined name `y`", **place}
    broken = report | {"code": None, "message": "SyntaxError"}
    elsewhere = report | {"filename": "/etc/other.py"}
    seen = fake_tool(scanners, json.dumps([report, broken, elsewhere]))
    [found], status = run_scanner("Ruff", {"app/a.py": "x = 1\nprint(y)\n", "web/b.js": "z"})
    assert (found.path, found.start, found.quote, found.kind) == ("app/a.py", 2, "print(y)", "bug")
    assert found.sources[0].by == "Ruff F821" and found.model == "" and status.status == "done"
    [(command, files)] = seen
    assert files == {"f0.py": "x = 1\nprint(y)\n"}  # only Python
    assert {"--isolated", "--ignore-noqa", "--no-respect-gitignore"} <= set(command)


def test_bandit_reports_become_findings(fake_tool):
    result = {
        "filename": "./f0.py", "line_number": 1, "line_range": [1, 2, 3], "test_id": "B602",
        "issue_text": "Shell is used. Be careful.", "issue_severity": "HIGH",
    }  # fmt: skip
    seen = fake_tool(scanners, json.dumps({"results": [result]}))
    [found], _ = run_scanner("Bandit", {"a.py": "run(\n  x,\n  shell=True)\n"})
    assert (found.start, found.end, found.severity, found.kind) == (1, 3, "high", "security")
    assert (found.title, found.explanation) == ("Shell is used", "Shell is used. Be careful.")
    assert "--ignore-nosec" in seen[0][0]


def test_semgrep_reports_become_findings_and_long_ranges_are_cut(fake_tool):
    result = {
        "check_id": "C.some.folder.js-rule", "path": "f0.js", "start": {"line": 1}, "end": {"line": 20},
        "extra": {"message": "Bad", "severity": "ERROR"},
    }  # fmt: skip
    seen = fake_tool(scanners, json.dumps({"results": [result]}))
    [found], _ = run_scanner("Semgrep", {"a.js": "x\n" * 20, "notes.md": "text"})
    assert (found.start, found.end, found.severity, found.sources[0].by) == (1, 8, "high", "Semgrep js-rule")
    assert found.quote == "\n".join("x" * 8)
    command, files = seen[0]
    assert list(files) == ["f0.js"] and {"--metrics=off", "--disable-nosem"} <= set(command)
    assert not any("p/" in part or "auto" in part for part in command)  # only our own rules, nothing is downloaded


@pytest.mark.parametrize("output", [ScannerFailed("it stopped with exit code 2"), "oops", "[1]", '{"a": 1}', "null"])
def test_a_broken_scanner_is_reported_as_failed(fake_tool, output):
    fake_tool(scanners, output)
    found, status = run_scanner("Bandit", {"a.py": "x\n"})
    assert (found, status.status) == ([], "failed") and status.detail


def test_every_scanner_says_why_it_did_not_run():
    _, reports = run_scanners({"a.js": "x\n"})
    assert [(r.name, r.status) for r in reports] == [("Ruff", "skipped"), ("Bandit", "skipped"), ("Semgrep", "skipped")]
    assert "no files" in reports[0].detail and "not installed" in reports[2].detail


def test_well_known_keys_are_hidden_without_gitleaks():
    texts = {"a.py": f"x = 1\nkey = '{KEY}'\n", "tests/t.py": f"k = '{KEY}'\n", "b.py": "y = 2\n"}
    safe, found, report = hide_secrets(texts)
    assert safe == {"a.py": "x = 1\nkey = '[hidden secret]'\n", "tests/t.py": "k = '[hidden secret]'\n", "b.py": "y = 2\n"}
    assert [(f.path, f.start, f.severity, f.quote) for f in found] == [
        ("a.py", 2, "high", "key = '[hidden secret]'"), ("tests/t.py", 1, "low", "k = '[hidden secret]'"),
    ]  # fmt: skip
    assert report.status == "skipped" and KEY not in repr((safe, found, report))


def leak(secret, line=2, end=None, file="f0.txt"):
    return {"File": file, "StartLine": line, "EndLine": end or line, "RuleID": "generic-api-key", "Secret": secret}


def test_values_found_by_gitleaks_are_hidden_everywhere_in_the_file(fake_tool):
    seen = fake_tool(secrets, json.dumps([leak("hunter2hunter2")]))
    safe, [found], report = hide_secrets({"conf/.env": "A=1\nPASS=hunter2hunter2\n# hunter2hunter2\n"})
    assert safe["conf/.env"] == "A=1\nPASS=[hidden secret]\n# [hidden secret]\n"
    assert (found.start, found.sources[0].by, report.status) == (2, "Gitleaks generic-api-key", "done")
    assert "--ignore-gitleaks-allow" in seen[0][0] and "hunter2" not in repr((found, report))


def test_short_decoded_and_long_values_are_hidden_too(fake_tool):
    fake_tool(secrets, json.dumps([leak("ab1"), leak("decoded-from-base64", 3), leak("line1\nline2", 4, 5)]))
    safe, found, _ = hide_secrets({"a.txt": "ab1 stays\np = ab1\nq = ZGVjb2RlZA==\nr = line1\nline2 end\nlast\n"})
    lines = safe["a.txt"].split("\n")
    assert lines[:3] == ["ab1 stays", "p = [hidden secret]", "[hidden secret]"]
    assert "line1" not in safe["a.txt"] and "line2" not in safe["a.txt"]
    assert lines[5] == "last" and len(lines) == 7  # line numbers stay right
    assert len(found) == 3


def test_a_reported_block_points_at_the_line_with_the_value(fake_tool):
    fake_tool(secrets, json.dumps([leak("c2hvcC1wYXNz", 1, 3), leak("c2hvcC1wYXNz", 3) | {"RuleID": "other"}]))
    _, [found], _ = hide_secrets({"a.txt": "kind: Secret\ndata:\n  password: c2hvcC1wYXNz\n"})
    assert (found.start, found.quote) == (3, "  password: [hidden secret]")


def test_two_secrets_on_one_line_are_both_hidden(fake_tool):
    twice = leak("hunter2hunter2", 1)
    fake_tool(secrets, json.dumps([twice, twice | {"RuleID": "other"}]))
    assert hide_secrets({"a.txt": "p = hunter2hunter2 # note"})[0]["a.txt"] == "p = [hidden secret] # note"
    fake_tool(secrets, json.dumps([twice, leak("decoded", 1)]))
    assert hide_secrets({"a.txt": "p = hunter2hunter2, q = ZGVjb2RlZA=="})[0]["a.txt"] == "[hidden secret]"


def test_a_broken_gitleaks_is_reported_and_known_formats_are_still_hidden(fake_tool):
    fake_tool(secrets, "not json")
    safe, found, report = hide_secrets({"a.py": f"k = '{KEY}'\n"})
    assert (report.status, len(found)) == ("failed", 1) and KEY not in safe["a.py"]


def test_a_leak_never_shows_its_value_when_printed():
    assert "hunter2" not in repr(secrets.Leak("a", 1, 1, "rule", "hunter2"))


def test_a_finding_ends_at_the_last_line_of_the_file():
    hit = scanners.Hit("f0.py", 1, 3, "X1", "Too wide", "low", "bug")  # some scanners also count the end of the file
    found = scanners.to_finding("Semgrep", hit, "a.py", "one\ntwo\n")
    assert (found.start, found.end, found.quote) == (1, 2, "one\ntwo")
