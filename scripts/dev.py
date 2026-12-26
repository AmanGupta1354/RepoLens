"""Starts the backend and frontend together: python scripts/dev.py (Ctrl+C stops both)."""

import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
VITE = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"


def main() -> int:
    node = shutil.which("node")
    if not node or not VITE.exists():
        print("Frontend packages are missing. Install Node, then run: npm --prefix frontend install")
        return 1

    # Vite runs through node directly: stopping npm on Windows would leave node running.
    backend = [sys.executable, "-m", "uvicorn", "repolens.main:app", "--app-dir", "backend", "--port", "8000"]
    processes = [
        subprocess.Popen(backend, cwd=ROOT),
        subprocess.Popen([node, str(VITE)], cwd=FRONTEND),
    ]
    try:
        while all(p.poll() is None for p in processes):
            time.sleep(0.5)
        print("One server stopped, so the other is being stopped too.")
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        for p in processes:
            if p.poll() is None:
                p.terminate()
        for p in processes:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:  # it may be waiting for a slow model
                p.kill()


if __name__ == "__main__":
    sys.exit(main())
