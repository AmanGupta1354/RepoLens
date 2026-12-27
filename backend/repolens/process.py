"""Environment for child processes: only what they need, never our keys."""

import os

ALLOWED = (
    "PATH", "HOME", "LANG", "TMPDIR",
    "SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP",
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR",
)  # fmt: skip
# Without SYSTEMDRIVE, taskkill needs 10 seconds to stop a scanner instead of half a second.


def child_env(**extra: str) -> dict[str, str]:
    env = {name: value for name, value in os.environ.items() if name.upper() in ALLOWED}
    return env | extra
