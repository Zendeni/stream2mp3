# stream2mp3

A small, explicit tool for extracting audio and converting it to MP3 from
supported public sources — 

The program resolves a given input (URL, identifier, file, or stdin),
downloads the best available audio stream, and outputs a clean MP3.

---

## What this does

- Accepts **single sources or batches**
- Automatically detects the source type:
  - Internet Archive item
  - YouTube video
  - (future: direct audio URLs, streaming manifests)
- Selects the **best available audio-only stream**
- Downloads Internet Archive audio using **HTTP range requests**
- Transcodes audio to MP3 using **ffmpeg**
- Supports **batch files** and **stdin piping**

---


## Requirements and usage

- Python **3.10+**
- `ffmpeg` installed and available in `PATH`

Check:
```bash
ffmpeg -version
```

python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt

## single
python main.py https://www.youtube.com/watch?v=dQw4w9WgXcQ

## batch
python main.py songs.txt

## stdin
cat songs.txt | python main.py

## options
--out <dir>          Output directory (default: out)
--chunk-bytes <n>    Download chunk size (default: 1 MiB)
--bitrate <kbps>     MP3 bitrate (default: 192)
--keep-temp          Keep intermediate files
-v, --verbose        Show classification and diagnostic info
