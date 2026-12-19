"""python -m iaw update [--from URL or FILE]: download the newest tests into ~/.iaw/library.

The engine and the tests are released apart, so a new test reaches everyone without a new version of iaw. From a
clone of the repo you never need this: the clone is the library.
"""
import io
import os
import shutil
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from iaw import engine

DEFAULT = "https://github.com/Rsjii/is-ai-working/archive/refs/heads/main.tar.gz"
KEEP = ("situations", "fixes", "profiles", "incidents")  # the library; the engine comes from pip


def fetch(source):
    """The archive's bytes, from an https URL or a local file."""
    if source.startswith("https://"):
        with urllib.request.urlopen(source, timeout=60) as r:
            return r.read()
    if source.startswith(("http://", "file:", "ftp:")):
        raise SystemExit("update: give an https URL or a path to a .tar.gz file")
    return Path(source).read_bytes()


def extract(data, dest):
    """Unpack only the library folders into dest. Refuses links, absolute paths and anything that leaves dest."""
    dest = Path(dest)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for m in tar.getmembers():
            parts = Path(m.name).parts
            if len(parts) < 2 or parts[1] not in KEEP:  # archives have one top folder: is-ai-working-main/
                continue
            rel = Path(*parts[1:])
            target = (dest / rel).resolve()
            if m.issym() or m.islnk() or rel.is_absolute() or ".." in rel.parts or \
                    not target.is_relative_to(dest.resolve()):
                raise SystemExit(f"update: refusing an unsafe entry in the archive: {m.name}")
            if m.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif m.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(tar.extractfile(m).read())


def run(source=DEFAULT, dest=None):
    dest = Path(dest or engine.CACHE)
    data = fetch(source)
    tmp = Path(tempfile.mkdtemp(prefix="iaw-library-"))
    try:
        extract(data, tmp)
        found = engine.load_situations(tmp / "situations") if (tmp / "situations").is_dir() else []
        if not found:
            raise SystemExit("update: the archive has no tests in situations/")
        bad = [f"{p.name}: {b}" for p, s in found for b in engine.validate(p, s, tmp)] + engine.duplicate_codes(found)
        if bad:
            raise SystemExit("update: the downloaded tests do not validate, nothing changed:\n" + "\n".join(bad))
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(tmp), str(dest))
    finally:
        if tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"{len(found)} tests in {dest}")
    if os.environ.get("IAW_LIBRARY"):
        print(f"note: IAW_LIBRARY is set, so iaw keeps using {os.environ['IAW_LIBRARY']}")
    return 0
