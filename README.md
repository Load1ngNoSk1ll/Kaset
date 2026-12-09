# Kaset

> A self-contained, zero-setup Python CLI for downloading audio from YouTube and YouTube Music as tagged, cover-embedded MP3 files.

**Kaset** (`v1.1.0`) handles dependency installation, FFmpeg discovery, daily `yt-dlp` updates, and fallback extraction strategies automatically—wrapped in a clean, colorful terminal UI powered by `rich`.

---


<img width="1122" height="704" alt="image" src="https://github.com/user-attachments/assets/a03f7cde-1814-4297-9217-aa915f6e222a" />



## Features

- **Zero-Config Bootstrapping** — Automatically installs missing dependencies (`yt-dlp[default]`, `rich`, `imageio-ffmpeg`) and creates a local `.kaset_venv` if your system Python is externally managed (PEP 668).
- **Daily `yt-dlp` Auto-Update** — Checks PyPI at most once every 24 hours and upgrades `yt-dlp` automatically when a newer release is available.
- **Automatic Tool Discovery** — Detects FFmpeg (local directory → system `PATH` → `imageio-ffmpeg`) and installed JavaScript runtimes (`deno`, `node`, or `bun`) for YouTube challenge handling.
- **Resilient Fallback Clients** — Automatically retries with alternative `player_client` profiles (`android_vr`, `ios`, `tv`) if YouTube returns HTTP 403, bot checks, or format errors.
- **Full Tagging & Cover Art** — Converts thumbnails to `.jpg` for universal media player support, writes ID3 metadata, and embeds cover art directly into the MP3.
- **Batch & Playlist Support** — Accepts single links, playlists, multiple pasted URLs, or `.txt` files (including drag-and-drop paths), with `.archive.txt` tracking to skip already-downloaded tracks.
- **Live Terminal UI & Diagnostics** — Thread-safe progress bar, metadata preview card, download summary table, persistent settings, and a built-in `--doctor` system check.

## Requirements

- **Python 3.9+**
- Optional (recommended for full YouTube compatibility): [Deno](https://www.google.com/search?q=https%3A%2F%2Fdeno.com%2F), Node.js, or Bun

All Python packages and FFmpeg are resolved or installed automatically on first run.

## Quick Start

### Interactive Mode

Run the script without arguments to launch the interactive prompt:

```bash
python Kaset.py
```

Inside interactive mode, you can paste one or more YouTube links, drop a `.txt` file path, or use quick commands:

| Command | Action |
| :--- | :--- |
| `s` | Open persistent settings (bitrate, cover art, output folder, browser cookies) |
| `d` | Run system diagnostics (`doctor`) |
| `q` | Exit the application |

### Command-Line Usage

```bash
# Download a single track at 320 kbps (default)
python Kaset.py "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

# Download at 192 kbps without cover art
python Kaset.py "https://youtu.be/dQw4w9WgXcQ" -q 192 --no-cover

# Download an entire playlist to a custom folder
python Kaset.py "https://www.youtube.com/playlist?list=..." --playlist -o ./Music

# Batch download from a text file using browser cookies
python Kaset.py links.txt --cookies-from-browser chrome

# Check Python, yt-dlp, FFmpeg, and JS runtime status
python Kaset.py --doctor
```

## CLI Options

| Flag | Description |
| :--- | :--- |
| `urls` | One or more YouTube URLs or `.txt` files containing links |
| `-q, --quality` | MP3 bitrate in kbps: `128`, `192`, `256`, or `320` |
| `-o, --output` | Custom output directory |
| `--no-cover` | Disable thumbnail downloading and cover-art embedding |
| `--playlist` | Download the entire playlist without prompting |
| `--cookies-from-browser` | Load cookies from `chrome`, `firefox`, `edge`, `brave`, `opera`, `safari`, or `vivaldi` |
| `--no-update` | Skip the daily `yt-dlp` update check |
| `--doctor` | Print a diagnostic report of all dependencies and paths |
| `--version` | Show the current version and exit |

## How It Works

1. **Bootstrap & Update** — Verifies required packages, creates a local virtual environment if needed, and checks for `yt-dlp` updates once per day.
2. **Probe** — Validates the URL (`youtube.com`, `youtu.be`, `music.youtube.com`, `youtube-nocookie.com`) and fetches metadata with `extract_flat` before downloading.
3. **Download & Convert** — Downloads `bestaudio/best` using 4 concurrent fragment threads, then runs the FFmpeg pipeline:
   - `FFmpegExtractAudio` → Transcodes audio to MP3 at the selected bitrate
   - `FFmpegThumbnailsConvertor` → Converts thumbnail to `.jpg`
   - `FFmpegMetadata` → Writes ID3 metadata tags
   - `EmbedThumbnail` → Embeds the `.jpg` cover into the MP3
4. **Report** — Displays a summary table with track numbers, filenames, individual file sizes, total size, and output directory.

## Generated Files

The script stores lightweight state files alongside `Kaset.py`:

- `.kaset_config.json` — Saved user preferences
- `.kaset_update_check` — Timestamp for the 24-hour update check
- `.kaset_venv/` — Local virtual environment (created only if needed)
- `Downloads/.archive.txt` — Tracks downloaded playlist items to prevent duplicates

## Disclaimer

Use this tool only for content you have the right to download.

