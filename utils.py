from __future__ import annotations

import hashlib
import os
from pathlib import Path


def ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def sha256_file(path: Path, bufsize: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            b = f.read(bufsize)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def atomic_rename(tmp_path: Path, final_path: Path) -> None:
    if final_path.exists():
        final_path.unlink()
    os.replace(tmp_path, final_path)
