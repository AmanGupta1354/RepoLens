"""Decides which files are worth reading, and says why the others are skipped."""

from pathlib import PurePosixPath

MAX_FILE_BYTES = 1_000_000

VENDORED_DIRS = {
    "node_modules", "bower_components", "vendor", "third_party", "site-packages", ".venv", "venv",
    "dist", "build", "out", "target", "coverage", ".next", ".nuxt", "__pycache__", ".git", ".idea", ".vscode",
}  # fmt: skip
LOCK_FILES = {
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock",
    "poetry.lock", "pipfile.lock", "uv.lock", "pdm.lock", "cargo.lock", "gemfile.lock", "composer.lock", "go.sum",
}  # fmt: skip
BINARY_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".tiff", ".avif", ".svg", ".pdf", ".psd",
    ".woff", ".woff2", ".ttf", ".otf", ".eot", ".mp3", ".mp4", ".wav", ".ogg", ".webm", ".mov",
    ".zip", ".gz", ".tar", ".7z", ".rar", ".jar", ".whl", ".exe", ".dll", ".so", ".dylib", ".bin", ".wasm",
    ".pyc", ".class", ".o", ".db", ".sqlite", ".sqlite3", ".pkl", ".pickle", ".joblib", ".npy", ".npz",
    ".h5", ".onnx", ".pt", ".pth", ".safetensors", ".parquet", ".feather", ".xlsx", ".xls", ".docx", ".pptx",
}  # fmt: skip
GENERATED_ENDINGS = ("_pb2.py", "_pb2_grpc.py", ".generated.ts", ".generated.js", ".gen.ts", ".gen.go", ".map")
MINIFIED_ENDINGS = (".min.js", ".min.css", ".min.mjs")
LANGUAGES = {
    ".py": "python", ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "typescript", ".mts": "typescript", ".cts": "typescript", ".tsx": "tsx",
}  # fmt: skip


def language_of(path: str) -> str | None:
    """Return the language if we can parse it, otherwise None."""
    return LANGUAGES.get(PurePosixPath(path).suffix.lower())


def skip_reason_by_path(path: str, size: int) -> str | None:
    """Check what can be decided before downloading the content."""
    parts = PurePosixPath(path.lower())
    if VENDORED_DIRS & set(parts.parts[:-1]):
        return "vendored or build folder"
    if parts.name in LOCK_FILES:
        return "lock file"
    if parts.name.endswith(MINIFIED_ENDINGS):
        return "minified"
    if parts.name.endswith(GENERATED_ENDINGS):
        return "generated"
    if parts.suffix in BINARY_SUFFIXES:
        return "binary or image"
    if size > MAX_FILE_BYTES:
        return "larger than 1 MB"
    return None


def skip_reason_by_content(path: str, data: bytes) -> str | None:
    if b"\0" in data[:8192]:
        return "binary or image"
    if data.startswith(b"version https://git-lfs.github.com/spec/"):
        return "stored in Git LFS"
    if language_of(path) or path.lower().endswith(".css"):
        header = data[:600].lower()
        if b"@generated" in header or b"do not edit" in header:
            return "generated"
        lines = data.count(b"\n") + 1
        if len(data) > 5000 and len(data) / lines > 300:
            return "minified"
    return None


def decode(data: bytes) -> str:
    """Decode to text with \\n line endings, so line numbers and quotes match on every OS."""
    return data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
