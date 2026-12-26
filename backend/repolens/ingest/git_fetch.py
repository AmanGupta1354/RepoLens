"""Downloads one commit and reads its files without ever checking them out.

Git fetches into a temporary bare repository, and we read file contents straight
from its object store. Because no working tree is written, repo hooks, submodules,
LFS filters and symlinks never get a chance to run or to point outside the repo.
"""

import subprocess
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from repolens.ingest.file_filter import decode, skip_reason_by_content, skip_reason_by_path
from repolens.process import child_env

MAX_REPO_BYTES = 100_000_000
MAX_FILES = 3000
FETCH_TIMEOUT_SECONDS = 180

SAFE_OPTIONS = [
    "-c", "core.hooksPath=/dev/null",
    "-c", "credential.helper=",  # never use the owner's saved logins, so private repos stay out
    "-c", "protocol.allow=never",
    "-c", "protocol.https.allow=always",
    "-c", "submodule.recurse=false",
    "-c", "fetch.recurseSubmodules=false",
    "-c", "gc.auto=0",
]  # fmt: skip


class IngestError(Exception):
    """A problem worth showing to the user as it is written."""


@dataclass
class SourceFile:
    path: str
    size: int
    text: str | None = None  # None when skipped
    skip_reason: str | None = None


def git_env() -> dict[str, str]:
    return child_env(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", GIT_LFS_SKIP_SMUDGE="1")


def run_git(*args: str, cwd: Path | None = None, timeout: int = 60, options: list[str] = SAFE_OPTIONS) -> bytes:
    done = subprocess.run(["git", *options, *args], cwd=cwd, env=git_env(), capture_output=True, timeout=timeout)
    if done.returncode != 0:
        raise IngestError(explain_git_error(done.stderr.decode("utf-8", "replace")))
    return done.stdout


def explain_git_error(stderr: str) -> str:
    low = stderr.lower()
    if "could not read username" in low or "not found" in low or "authentication failed" in low:
        return "Repository not found, or it is private."
    if "could not resolve host" in low or "unable to access" in low or "timed out" in low:
        return "Could not reach GitHub. Check your internet connection."
    return "Git failed: " + (stderr.strip().splitlines() or ["unknown error"])[-1][:200]


def latest_commit(url: str) -> str:
    """Ask for the newest commit on the default branch. This also proves the repo is public."""
    try:
        output = run_git("ls-remote", "--", url, "HEAD", timeout=30).decode()
    except subprocess.TimeoutExpired:
        raise IngestError("GitHub did not answer in time.") from None
    if not output.strip():
        raise IngestError("This repository is empty.")
    return output.split()[0]


def folder_size(folder: Path) -> int:
    total = 0
    for path in folder.rglob("*"):
        try:
            total += path.stat().st_size if path.is_file() else 0
        except OSError:
            pass  # git renames temporary files while we look
    return total


def fetch_commit(url: str, sha: str, repo: Path, options: list[str] = SAFE_OPTIONS) -> None:
    """Fetch one commit, stopping if it grows too big or takes too long."""
    run_git("init", "--quiet", "--bare", "--template=", str(repo), options=options)
    command = ["git", *options, "fetch", "--quiet", "--depth", "1", "--no-tags", "--", url, sha]
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, cwd=repo, env=git_env(), stdout=subprocess.DEVNULL, stderr=errors)
        started = time.monotonic()
        try:
            while process.poll() is None:
                if folder_size(repo) > MAX_REPO_BYTES:
                    raise IngestError("This repository is larger than the 100 MB limit.")
                if time.monotonic() - started > FETCH_TIMEOUT_SECONDS:
                    raise IngestError("Downloading the repository took too long.")
                time.sleep(0.2)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
        if process.returncode != 0:
            errors.seek(0)
            raise IngestError(explain_git_error(errors.read().decode("utf-8", "replace")))
    if folder_size(repo) > MAX_REPO_BYTES:
        raise IngestError("This repository is larger than the 100 MB limit.")


def list_files(repo: Path, sha: str) -> Iterator[tuple[str, str, str, int]]:
    """Yield (mode, blob id, path, size). Submodules have no size and get 0."""
    for entry in run_git("ls-tree", "-r", "-l", "-z", sha, cwd=repo).split(b"\0"):
        if entry:
            info, path = entry.split(b"\t", 1)
            mode, _type, blob, size = info.split()
            yield mode.decode(), blob.decode(), path.decode("utf-8", "replace"), int(size) if size != b"-" else 0


def read_blobs(repo: Path, blobs: list[str]) -> list[bytes]:
    """Read many files with one git process."""
    if not blobs:
        return []
    done = subprocess.run(
        ["git", *SAFE_OPTIONS, "cat-file", "--batch"],
        cwd=repo, env=git_env(), input="\n".join(blobs).encode(), capture_output=True, timeout=120,
    )  # fmt: skip
    contents, position, output = [], 0, done.stdout
    for blob in blobs:
        # Each answer is "<id> blob <size>\n<content>\n".
        header_end = output.find(b"\n", position)
        header = output[position:header_end].split() if header_end != -1 else []
        if len(header) != 3 or header[0].decode() != blob:
            raise IngestError("Git returned unexpected data while reading files.")
        size = int(header[2])
        contents.append(output[header_end + 1 : header_end + 1 + size])
        position = header_end + 1 + size + 1
    return contents


def read_files(repo: Path, sha: str) -> list[SourceFile]:
    files: list[SourceFile] = []
    wanted: list[tuple[SourceFile, str]] = []
    for mode, blob, path, size in list_files(repo, sha):
        file = SourceFile(path, size)
        files.append(file)
        if mode == "120000":
            file.skip_reason = "symlink"
        elif mode == "160000":
            file.skip_reason = "submodule"
        elif any(ord(c) < 32 for c in path):
            file.skip_reason = "unsafe file name"
        else:
            file.skip_reason = skip_reason_by_path(path, size)
        if file.skip_reason is None:
            wanted.append((file, blob))
    if len(wanted) > MAX_FILES:
        raise IngestError(f"This repository has {len(wanted):,} readable files. The limit is {MAX_FILES:,}.")

    for (file, _), data in zip(wanted, read_blobs(repo, [blob for _, blob in wanted])):
        file.skip_reason = skip_reason_by_content(file.path, data)
        if file.skip_reason is None:
            file.text = decode(data)
    if not any(file.text for file in files):
        raise IngestError("No readable source files were found in this repository.")
    return files


def download(url: str, sha: str, options: list[str] = SAFE_OPTIONS) -> list[SourceFile]:
    # ignore_cleanup_errors: Windows may briefly keep git's files open.
    with tempfile.TemporaryDirectory(prefix="repolens-", ignore_cleanup_errors=True) as folder:
        repo = Path(folder) / "repo.git"
        fetch_commit(url, sha, repo, options)
        return read_files(repo, sha)
