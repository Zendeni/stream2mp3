from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import requests


@dataclass(frozen=True)
class IAAudioFile:
    identifier: str
    name: str
    format: str
    size_bytes: Optional[int]
    md5: Optional[str]
    sha1: Optional[str]
    download_url: str


IA_METADATA_URL = "https://archive.org/metadata/{identifier}"
IA_DOWNLOAD_BASE = "https://archive.org/download/{identifier}/{name}"


PREFERRED_FORMAT_KEYS = [
    "FLAC",
    "VBR MP3",
    "MP3",
    "OGG VORBIS",
    "OGG",
    "M4A",
    "AAC",
    "WAVE",
    "WAV",
]


def _safe_int(x: Any) -> Optional[int]:
    try:
        return int(x)
    except Exception:
        return None


def fetch_metadata(identifier: str, timeout: int = 20) -> Dict[str, Any]:
    url = IA_METADATA_URL.format(identifier=identifier)
    r = requests.get(url, timeout=timeout)
    r.raise_for_status()
    return r.json()


def list_audio_files(identifier: str, meta: Dict[str, Any]) -> List[IAAudioFile]:
    files = meta.get("files", [])
    out: List[IAAudioFile] = []

    for f in files:
        fmt = (f.get("format") or "").strip()
        name = (f.get("name") or "").strip()
        if not fmt or not name:
            continue

        lower_name = name.lower()
        is_audio_ext = lower_name.endswith((".mp3", ".ogg", ".m4a", ".aac", ".flac", ".wav", ".opus"))
        is_audio_format = any(k.lower() in fmt.lower() for k in PREFERRED_FORMAT_KEYS) or "audio" in fmt.lower()

        if not (is_audio_ext or is_audio_format):
            continue

        size = _safe_int(f.get("size"))
        md5 = f.get("md5")
        sha1 = f.get("sha1")

        download_url = IA_DOWNLOAD_BASE.format(identifier=identifier, name=name)
        out.append(
            IAAudioFile(
                identifier=identifier,
                name=name,
                format=fmt,
                size_bytes=size,
                md5=md5,
                sha1=sha1,
                download_url=download_url,
            )
        )

    return out


def choose_best_audio_file(candidates: List[IAAudioFile]) -> IAAudioFile:
    if not candidates:
        raise ValueError("No audio-like files found in this item metadata.")

    def score(f: IAAudioFile) -> Tuple[int, int]:
        fmt = f.format.lower()
        rank = len(PREFERRED_FORMAT_KEYS) + 10
        for i, key in enumerate(PREFERRED_FORMAT_KEYS):
            if key.lower() in fmt or f.name.lower().endswith((".flac", ".mp3", ".ogg", ".m4a", ".aac", ".wav", ".opus")):
                if key.lower() in fmt:
                    rank = i
                    break

        size = f.size_bytes or 0
        return (rank, -size)

    return sorted(candidates, key=score)[0]
