"""Starts the backend and frontend together: python scripts/dev.py (Ctrl+C stops both)."""

import argparse
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
VITE = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"


def is_free(port: int) -> bool:
    """Another program may listen on only one of the two local addresses, so both are tried."""
    for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        with socket.socket(family) as connection:
            connection.settimeout(1)
            if connection.connect_ex((address, port)) == 0:
                return False
    return True


def main() -> int:
    options = argparse.ArgumentParser(description="Starts the backend and frontend together.")
    options.add_argument("--port", type=int, default=5174, help="port of the web page (default: 5174)")
    options.add_argument("--api-port", type=int, default=8010, help="port of the backend (default: 8010)")
    chosen = options.parse_args()
    for name, port in (("--port", chosen.port), ("--api-port", chosen.api_port)):
        if not is_free(port):
            print(f"Another program uses port {port}. Close it, or choose another port: python scripts/dev.py {name} {port + 1}")
            return 1

    node = shutil.which("node")
    if not node or not VITE.exists():
        print("Frontend packages are missing. Install Node, then run: npm --prefix frontend install")
        return 1

    # Vite runs through node directly: stopping npm on Windows would leave node running.
    backend = [sys.executable, "-m", "uvicorn", "repolens.main:app", "--app-dir", "backend", "--port", str(chosen.api_port)]
    ports = {"REPOLENS_PORT": str(chosen.port), "REPOLENS_API_PORT": str(chosen.api_port)}
    processes = [
        subprocess.Popen(backend, cwd=ROOT),
        subprocess.Popen([node, str(VITE)], cwd=FRONTEND, env={**os.environ, **ports}),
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
