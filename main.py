from __future__ import annotations

import argparse
import sys
import re
from pathlib import Path
from typing import Literal, TypedDict
from urllib.parse import urlparse, parse_qs

from chunk_downloader import download_in_ranges
from ia_client import fetch_metadata, list_audio_files, choose_best_audio_file
from transcode import transcode_to_mp3
from utils import ensure_dir


# ---------- Domain registry ----------
KNOWN_DOMAINS = {
    # Supported
    "archive.org": "internet_archive",
    "www.archive.org": "internet_archive",

    "youtube.com": "youtube",
    "www.youtube.com": "youtube",
    "youtu.be": "youtube",

    # Recognized but not supported yet
    "soundcloud.com": "soundcloud",
    "www.soundcloud.com": "soundcloud",
}


# ---------- Types ----------

class ResolvedSource(TypedDict):
    kind: Literal["ia", "youtube", "direct", "unknown"]
    identifier: str | None
    url: str | None
    reason: list[str]


# ---------- Helpers ----------

def sanitize_filename(name: str, max_length: int = 200) -> str:
    name = re.sub(r'[<>:"/\\|?*]', '', name)
    name = re.sub(r'\s+', ' ', name).strip()
    return name[:max_length]


def read_sources_from_file(path: Path) -> list[str]:
    sources: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        sources.append(line)
    return sources


# ---------- Source resolution ----------

def resolve_source(source: str) -> ResolvedSource:
    source = source.strip()
    reasons: list[str] = []

    if not source.startswith(("http://", "https://")):
        return {
            "kind": "ia",
            "identifier": source,
            "url": None,
            "reason": ["No URL scheme detected, assuming Internet Archive identifier"],
        }

    parsed = urlparse(source)
    lower_path = parsed.path.lower()
    query = parse_qs(parsed.query)

    domain_type = None
    for domain, dtype in KNOWN_DOMAINS.items():
        if parsed.netloc.endswith(domain):
            domain_type = dtype
            reasons.append(f"Recognized domain: {dtype}")
            break

    if not domain_type:
        reasons.append("Domain not recognized")

    # ---- Internet Archive ----
    if domain_type == "internet_archive":
        parts = [p for p in parsed.path.split("/") if p]
        if "details" in parts:
            idx = parts.index("details")
            if idx + 1 < len(parts):
                return {
                    "kind": "ia",
                    "identifier": parts[idx + 1],
                    "url": source,
                    "reason": reasons + ["details page detected"],
                }

        return {
            "kind": "ia",
            "identifier": None,
            "url": source,
            "reason": reasons + ["No /details/<identifier> segment found"],
        }

    # ---- YouTube ----
    if domain_type == "youtube":
        video_id = query.get("v", [None])[0]
        if not video_id and parsed.netloc.endswith("youtu.be"):
            video_id = parsed.path.lstrip("/") or None

        return {
            "kind": "youtube",
            "identifier": video_id,
            "url": source,
            "reason": reasons + (
                ["YouTube video ID extracted"] if video_id else ["No video ID found"]
            ),
        }

    # ---- Direct audio (future support) ----
    if lower_path.endswith((".mp3", ".ogg", ".m4a", ".aac", ".flac", ".wav")):
        return {
            "kind": "direct",
            "identifier": None,
            "url": source,
            "reason": reasons + ["Direct audio file detected (not yet supported)"],
        }

    if lower_path.endswith((".mpd", ".m3u8")):
        reasons.append("Streaming manifest detected (not yet supported)")

    return {
        "kind": "unknown",
        "identifier": None,
        "url": source,
        "reason": reasons or ["No known media patterns detected"],
    }


# ---------- YouTube downloader ----------

def download_youtube_audio(video_id: str, output_dir: Path) -> Path:
    import yt_dlp

    with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
        info = ydl.extract_info(
            f"https://www.youtube.com/watch?v={video_id}",
            download=False,
        )

    title = info.get("title", f"youtube_{video_id}")
    safe_title = sanitize_filename(title)
    output_template = output_dir / f"{safe_title}.%(ext)s"

    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": str(output_template),
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ],
        "quiet": True,
        "no_warnings": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([f"https://www.youtube.com/watch?v={video_id}"])

    return output_dir / f"{safe_title}.mp3"


# ---------- Diagnostics ----------

def describe_url(url: str) -> dict:
    parsed = urlparse(url)
    return {
        "scheme": parsed.scheme,
        "netloc": parsed.netloc,
        "path": parsed.path,
        "query": parse_qs(parsed.query),
        "fragment": parsed.fragment or None,
    }


# ---------- Processing ----------

def process_source(source: str, args: argparse.Namespace, out_dir: Path) -> None:
    print("[+] stream2mp3")
    print(f"[+] Input: {source}")

    resolved = resolve_source(source)

    # ---- Internet Archive ----
    if resolved["kind"] == "ia":
        if not resolved["identifier"]:
            print("[-] Invalid Internet Archive link.")
            if args.verbose and resolved["url"]:
                print("\n[?] Classification reasoning")
                for r in resolved["reason"]:
                    print(f"    - {r}")
            return

        identifier = resolved["identifier"]
        print(f"[+] Internet Archive ID: {identifier}")

        meta = fetch_metadata(identifier)
        audio_candidates = list_audio_files(identifier, meta)

        if not audio_candidates:
            print("[-] No audio streams found.")
            return

        best_audio = choose_best_audio_file(audio_candidates)
        raw_audio_path = out_dir / best_audio.name

        download_in_ranges(
            url=best_audio.download_url,
            out_path=raw_audio_path,
            chunk_bytes=args.chunk_bytes,
        )

        mp3_path = out_dir / f"{raw_audio_path.stem}.mp3"
        transcode_to_mp3(raw_audio_path, mp3_path, args.bitrate)

        if not args.keep_temp:
            raw_audio_path.unlink(missing_ok=True)

        print(f"[+] MP3 generated: {mp3_path}")
        return

    # ---- YouTube ----
    if resolved["kind"] == "youtube":
        if not resolved["identifier"]:
            print("[-] Could not extract YouTube video ID.")
            return

        mp3_path = download_youtube_audio(resolved["identifier"], out_dir)
        print(f"[+] MP3 generated: {mp3_path}")
        return

    # ---- Unsupported ----
    print("[!] Unsupported source.")
    if args.verbose and resolved["url"]:
        print("\n[?] Input analysis")
        for k, v in describe_url(resolved["url"]).items():
            print(f"    {k:9}: {v}")
        print("\n[?] Classification reasoning")
        for r in resolved["reason"]:
            print(f"    - {r}")


# ---------- CLI ----------

def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="stream2mp3 — single or batch audio extraction"
    )
    ap.add_argument("source", help="URL or songs.txt file")
    ap.add_argument("--out", default="out")
    ap.add_argument("--chunk-bytes", type=int, default=1024 * 1024)
    ap.add_argument("--bitrate", type=int, default=192)
    ap.add_argument("--keep-temp", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    return ap.parse_args()


# ---------- Main ----------
print("### RUNNING UPDATED main.py ###")

def main() -> None:
    args = parse_args()
    out_dir = Path(args.out)
    ensure_dir(out_dir)

    raw_input = (
        sys.stdin.read().strip()
        if not sys.stdin.isatty()
        else args.source
    )

    path = Path(raw_input)

    # ---- Batch mode FIRST ----
    if path.is_file() and path.suffix.lower() == ".txt":
        print(f"[+] Batch mode: reading sources from {path}")
        sources = read_sources_from_file(path)

        if not sources:
            print("[-] No valid sources found in file.")
            sys.exit(1)

        for idx, source in enumerate(sources, start=1):
            print(f"\n=== [{idx}/{len(sources)}] ===")
            try:
                process_source(source, args, out_dir)
            except Exception as e:
                print(f"[!] Error processing {source}: {e}")

        return  # IMPORTANT: stop here

    # ---- Single source mode ----
    process_source(raw_input, args, out_dir)



if __name__ == "__main__":
    main()
