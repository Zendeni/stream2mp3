from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import requests

from utils import ensure_dir, atomic_rename


@dataclass(frozen=True)
class DownloadResult:
    final_path: Path
    bytes_written: int
    content_length: Optional[int]
    used_ranges: bool


def head_content_length(url: str, timeout: int = 20) -> Optional[int]:
    try:
        r = requests.head(url, allow_redirects=True, timeout=timeout)
        r.raise_for_status()
        cl = r.headers.get("Content-Length")
        return int(cl) if cl is not None else None
    except Exception:
        return None


def supports_range(url: str, timeout: int = 20) -> bool:
    headers = {"Range": "bytes=0-0"}
    r = requests.get(url, headers=headers, stream=True, timeout=timeout)
    return r.status_code == 206


def download_in_ranges(
    url: str,
    out_path: Path,
    chunk_bytes: int = 1024 * 1024,
    timeout: int = 30,
) -> DownloadResult:
    """
    Downloads a file via HTTP Range requests, writing to a temp file and then atomically renaming.
    If Range isn't supported, falls back to a normal streaming download.
    """
    ensure_dir(out_path.parent)
    tmp_path = out_path.with_suffix(out_path.suffix + ".part")

    total_len = head_content_length(url, timeout=timeout)
    range_ok = supports_range(url, timeout=timeout)

    bytes_written = 0

    if range_ok and total_len and total_len > 0:
        
        with tmp_path.open("wb") as f:
            start = 0
            while start < total_len:
                end = min(start + chunk_bytes - 1, total_len - 1)
                headers = {"Range": f"bytes={start}-{end}"}
                r = requests.get(url, headers=headers, stream=True, timeout=timeout)
                if r.status_code != 206:

                    break

                for block in r.iter_content(chunk_size=64 * 1024):
                    if block:
                        f.write(block)
                        bytes_written += len(block)

                start = end + 1

        if bytes_written == total_len:
            atomic_rename(tmp_path, out_path)
            return DownloadResult(out_path, bytes_written, total_len, used_ranges=True)

        if tmp_path.exists():
            tmp_path.unlink()

    with tmp_path.open("wb") as f:
        r = requests.get(url, stream=True, timeout=timeout)
        r.raise_for_status()
        total_len = int(r.headers.get("Content-Length")) if r.headers.get("Content-Length") else total_len
        for block in r.iter_content(chunk_size=256 * 1024):
            if block:
                f.write(block)
                bytes_written += len(block)

    atomic_rename(tmp_path, out_path)
    return DownloadResult(out_path, bytes_written, total_len, used_ranges=False)