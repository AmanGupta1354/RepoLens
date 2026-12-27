"""Gives the scanners something to read, and runs them.

The files are copied into a temporary folder under names that we make up, such as f12.py. So no
path from the repository can point outside the folder, and no scanner recognises a settings file
from the repository, because pyproject.toml or .semgrepignore are not called that any more.
"""

import logging
import os
import shutil
import signal
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from repolens.ingest.file_filter import language_of
from repolens.process import child_env
from repolens.settings import ROOT

TOOLS = ROOT / ".venv-tools" / ("Scripts" if os.name == "nt" else "bin")
WORK = ROOT / "data" / "scan"  # not the system's temporary folder: Semgrep cannot open its sockets in some of those
TIMEOUT_SECONDS = 120
KEPT_SUFFIXES = {".yaml", ".yml", ".tf", ".hcl"}  # Gitleaks has extra rules for these. All other files become .txt

log = logging.getLogger("repolens.review")


class ScannerFailed(Exception):
    pass


def find_tool(name: str) -> str | None:
    """Look in the scanners' own environment first, then in the normal places."""
    return shutil.which(name, path=str(TOOLS)) or shutil.which(name)


def installed_tools() -> list[str]:
    return [name for name in ("ruff", "bandit", "semgrep", "gitleaks") if find_tool(name)]


@contextmanager
def plain_copies(texts: dict[str, str]) -> Iterator[tuple[Path, dict[str, str]]]:
    """Yield the folder with the copies, and which repository path each made-up name stands for."""
    WORK.mkdir(parents=True, exist_ok=True)
    # ignore_cleanup_errors: Windows may briefly keep a scanner's files open.
    with tempfile.TemporaryDirectory(prefix="scan-", dir=WORK, ignore_cleanup_errors=True) as place:
        folder = Path(place) / "files"
        folder.mkdir()
        paths = {}
        for number, (path, text) in enumerate(texts.items()):
            suffix = PurePosixPath(path).suffix.lower()
            name = f"f{number}{suffix if language_of(path) or suffix in KEPT_SUFFIXES else '.txt'}"
            (folder / name).write_text(text, encoding="utf-8", newline="\n")
            paths[name] = path
        yield folder, paths


def run_tool(command: list[str], folder: Path, **env: str) -> str:
    """Run a scanner without our keys, and return what it printed."""
    own_temp = folder.parent / "temp"  # deleted together with the copies
    own_temp.mkdir(exist_ok=True)
    env |= {"PYTHONUTF8": "1", "TEMP": str(own_temp), "TMP": str(own_temp), "TMPDIR": str(own_temp)}
    # Files, not pipes: a child of a stopped scanner can hold a pipe open, and we would wait for it forever.
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        try:
            process = subprocess.Popen(
                command, cwd=folder, env=child_env(**env), stdin=subprocess.DEVNULL, stdout=output, stderr=errors,
                start_new_session=True,
            )  # fmt: skip
        except OSError as error:
            raise ScannerFailed(f"it could not be started ({type(error).__name__})") from None
        try:
            code = process.wait(TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            raise ScannerFailed(f"it was stopped after {TIMEOUT_SECONDS} seconds") from None
        finally:
            if process.poll() is None:
                stop_with_children(process)
        output.seek(0)
        errors.seek(0)
        if code != 0:
            lines = errors.read().decode("utf-8", "replace").strip().splitlines()
            log.warning(
                "%s: exit code %d, last message: %s", Path(command[0]).stem, code, ascii((lines or [""])[-1][:300])
            )
            raise ScannerFailed(f"it stopped with exit code {code}")
        return output.read().decode("utf-8", "replace")


def stop_with_children(process: subprocess.Popen) -> None:
    """Semgrep starts other programs. Stopping only the first one would leave them running."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], env=child_env(), capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait()
