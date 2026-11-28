#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Copy the host-independent CityGML core from the openGeoBIM repository.

The core (reader, model, geometry helpers; standard library only) is developed
in https://github.com/h4ppysh4dow/openGeoBIM under ``src/citygml``. This add-on
ships a verbatim copy so that it works without extra Python packages. Never
edit the copy by hand: change the core upstream and re-run this script.

    python3 tools/sync_core.py /path/to/openGeoBIM [commit]

Files are taken from the given commit (default ``HEAD``) via ``git show``, so
uncommitted changes never leak in. ``VENDORED.json`` records commit and hashes;
``--check`` verifies that the copy is unmodified.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

FILES = ("__init__.py", "model.py", "geometry.py", "reader.py")
SRC_DIR = "src/citygml"
DEST = Path(__file__).resolve().parent.parent / "freecad" / "opengeobim" / "citygml"
PIN = DEST / "VENDORED.json"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check() -> int:
    pin = json.loads(PIN.read_text(encoding="utf-8"))
    bad = [name for name, digest in pin["sha256"].items()
           if sha256((DEST / name).read_bytes()) != digest]
    if bad:
        print("modified vendored files: " + ", ".join(bad))
        return 1
    print("vendored core matches %s" % pin["commit"])
    return 0


def sync(repo: Path, rev: str) -> int:
    def git(*args: str) -> bytes:
        return subprocess.run(("git", "-C", str(repo)) + args, check=True,
                              capture_output=True).stdout

    commit = git("rev-parse", rev).decode().strip()
    DEST.mkdir(parents=True, exist_ok=True)
    digests = {}
    for name in FILES:
        data = git("show", "%s:%s/%s" % (commit, SRC_DIR, name))
        (DEST / name).write_bytes(data)
        digests[name] = sha256(data)
    PIN.write_text(json.dumps({
        "source": "https://github.com/h4ppysh4dow/openGeoBIM",
        "path": SRC_DIR,
        "commit": commit,
        "sha256": digests,
    }, indent=2) + "\n", encoding="utf-8")
    print("synced %d files from %s" % (len(FILES), commit))
    return 0


def main(argv) -> int:
    if len(argv) == 2 and argv[1] == "--check":
        return check()
    if len(argv) not in (2, 3):
        print(__doc__)
        return 2
    return sync(Path(argv[1]), argv[2] if len(argv) == 3 else "HEAD")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
