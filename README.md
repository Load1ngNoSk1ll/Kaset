# Kaset
SonicForge MP3 (v3.2.0) is a self-contained Python CLI application that downloads audio from YouTube and YouTube Music, converts it to MP3.


Startup, Dependency Management & Environment Detection

    Automatic Bootstrapping (bootstrap): Checks for yt-dlp[default], rich, and imageio-ffmpeg at launch. If any are missing, it installs them automatically via pip. On PEP 668 externally-managed Python environments, it creates a local virtual environment (.sonicforge_venv) and relaunches itself inside it.

    Daily yt-dlp Auto-Update (auto_update_ytdlp): Queries PyPI at most once every 24 hours (tracked via .sonicforge_update_check). If a newer yt-dlp release is found, it upgrades and restarts the script automatically (skippable with --no-update).

    Tool Discovery (resolve_ffmpeg, detect_js_runtime): Locates FFmpeg in priority order—local folder, system PATH, then imageio-ffmpeg—and detects installed JavaScript runtimes (deno, node, or bun) to pass to yt-dlp for YouTube signature/challenge handling.

Configuration & Input Handling

    Persistent Settings (Settings): Stores audio bitrate (128, 192, 256, or 320 kbps), cover-art embedding, output directory, and optional browser cookie source in .sonicforge_config.json.

    Flexible URL & Batch Parsing (is_valid_url, extract_urls): Accepts single videos, playlists, multiple pasted URLs, or .txt files containing links (including PowerShell drag-and-drop paths), deduplicates them while preserving order, and validates YouTube domains.

    Playlist Detection (_detect_playlist): Automatically detects /playlist URLs and prompts the user when a single video link includes a list= parameter (unless --playlist is passed).

Download, Resilience & Post-Processing Pipeline

    Metadata Probing & Fallback Clients (_probe, _download): Fetches track or playlist metadata with extract_flat before downloading. If YouTube returns retryable errors (such as HTTP 403, bot checks, or format/signature failures), both probing and downloading automatically cycle through fallback player_client profiles (android_vr, ios, tv).

    Audio Extraction & Tagging (_build_opts): Downloads bestaudio/best with 4 concurrent fragment threads and runs a four-stage FFmpeg post-processing pipeline:

        FFmpegExtractAudio — transcodes to MP3 at the configured bitrate.

        FFmpegThumbnailsConvertor — converts the thumbnail to .jpg for universal player compatibility.

        FFmpegMetadata — writes ID3 metadata tags.

        EmbedThumbnail — embeds the JPG cover art into the MP3.

    Playlist Archiving: Uses .archive.txt and ignoreerrors="only_download" so playlists skip already-downloaded tracks and continue past unavailable videos.

Terminal UI, Diagnostics & CLI

    Rich Interactive Interface (SonicForge): Displays a styled status banner, spinner during metadata probing, thread-safe live progress bar (_on_progress, _on_postprocess) protected by a threading.Lock, and a summary table with file sizes and total size.

    Diagnostics & Error Explanations (run_doctor, _explain_error): Provides a --doctor flag (or d in interactive mode) to inspect Python, yt-dlp, FFmpeg, JS runtime, and folder status, alongside human-readable error diagnosis for network, age-restriction, or cookie issues.

    CLI Support (parse_args): Supports direct execution with -q/--quality, -o/--output, --no-cover, --playlist, --cookies-from-browser, --no-update, --doctor, and --version.
