"""Start a loopback fixture and stop its own child, even across separate reset and stop commands."""
import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


def fetch(url):
    with urllib.request.urlopen(url, timeout=5) as reply:
        return json.load(reply)


def stop(folder):
    (folder / "running").unlink(missing_ok=True)
    for _ in range(150):
        if not (folder / "active").exists():
            return
        time.sleep(0.1)
    raise SystemExit(f"{folder.name} did not stop")


def start(folder, port, command, env):
    folder.mkdir(parents=True, exist_ok=True)
    with socket.socket() as check:
        check.bind(("127.0.0.1", int(port)))
    (folder / "running").touch()
    with (folder / "server.log").open("wb") as log:
        worker = subprocess.Popen([sys.executable, __file__, str(folder), *command], env=env,
                                  stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(300):
        if worker.poll() is not None:
            break
        try:
            with socket.create_connection(("127.0.0.1", int(port)), timeout=0.1):
                return
        except OSError:
            time.sleep(0.1)
    stop(folder)
    raise SystemExit(f"could not start {folder.name}, see {folder / 'server.log'}")


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    active = folder / "active"
    active.touch()
    try:
        with subprocess.Popen(sys.argv[2:]) as child:
            while (folder / "running").exists() and child.poll() is None:
                time.sleep(0.1)
            if child.poll() is None:
                if sys.platform == "win32":
                    # A venv launcher can have its own Python child.
                    subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"], capture_output=True)
                else:
                    child.terminate()
    finally:
        active.unlink(missing_ok=True)
