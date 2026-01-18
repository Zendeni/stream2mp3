from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Optional


class FFmpegNotFoundError(RuntimeError):
    pass


def ensure_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise FFmpegNotFoundError(
            "ffmpeg not found in PATH. Install ffmpeg and ensure `ffmpeg` is callable from your terminal."
        )


def transcode_to_mp3(
    input_path: Path,
    output_path: Path,
    bitrate_kbps: int = 192,
    timeout: Optional[int] = None,
) -> None:
    ensure_ffmpeg()
    output_path.parent.mkdir(parents=True, exist_ok=True)


    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(input_path),
        "-vn",
        "-c:a",
        "libmp3lame",
        "-b:a",
        f"{bitrate_kbps}k",
        str(output_path),
    ]

    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\nSTDERR:\n{p.stderr}\nSTDOUT:\n{p.stdout}")
