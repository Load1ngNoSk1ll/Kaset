#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kaset v1.1 - YouTube -> Etiketli, Kapaklı MP3 İndirici

Özellikler:
  * Çift dil desteği: Türkçe (tr) ve İngilizce (en) — 'tr' veya 'en' yazarak anında geçiş
  * Eksik kütüphaneleri otomatik kurar (yt-dlp, rich, imageio-ffmpeg)
  * Sistem Python'u korumalıysa (PEP 668) yerel sanal ortama geçer
  * yt-dlp'yi günde en fazla 1 kez kontrol eder, yeniyse günceller ve yeniden başlar
  * FFmpeg ve JS çalışma zamanını (Deno/Node/Bun) otomatik algılar
  * Tek video, oynatma listesi, çoklu link ve .txt dosyasından toplu indirme
  * Otomatik JPG kapak gömme, ID3 metadata etiketleme, 128-320 kbps kalite seçimi
  * YouTube 403 / bot / format hatalarında akıllı istemci (player_client) yedeklemesi
  * Seçmeli ayarlar menüsü, canlı ilerleme çubuğu, özet tablosu ve sistem tanı (--doctor)
  * Komut satırı desteği: python Kaset.py <link> -q 192 --no-cover --lang en

Not: Yalnızca indirme hakkına sahip olduğunuz içerikler için kullanın.
"""
from __future__ import annotations

import sys

if sys.version_info < (3, 9):
    sys.exit("Kaset için Python 3.9 veya üstü gerekli. / Python 3.9+ is required for Kaset.")

import argparse
import importlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlparse

# ===========================
# SABİTLER
# ===========================
APP_NAME = "Kaset"
VERSION = "1.1.0"
APP_DIR = Path(__file__).resolve().parent
VENV_DIR = APP_DIR / ".kaset_venv"
CONFIG_FILE = APP_DIR / ".kaset_config.json"
UPDATE_STAMP = APP_DIR / ".kaset_update_check"

REQUIRED = {
    "yt_dlp": "yt-dlp[default]",
    "rich": "rich",
    "imageio_ffmpeg": "imageio-ffmpeg",
}

VALID_HOSTS = {
    "youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "youtube-nocookie.com",
}

QUALITIES = ["128", "192", "256", "320"]
BROWSERS = ["", "chrome", "firefox", "edge", "brave", "opera", "safari", "vivaldi"]
LANGS = ["tr", "en"]

# YouTube hata verdiğinde sırayla denenecek yedek istemciler
FALLBACK_CLIENTS = [
    ["android_vr"],
    ["ios"],
    ["tv"],
]

PP_LABELS = {
    "tr": {
        "FFmpegExtractAudio": "MP3'e dönüştürülüyor",
        "FFmpegThumbnailsConvertor": "Kapak JPG'ye çevriliyor",
        "FFmpegMetadata": "ID3 etiketleri yazılıyor",
        "EmbedThumbnail": "Kapak MP3'e gömülüyor",
    },
    "en": {
        "FFmpegExtractAudio": "Converting to MP3",
        "FFmpegThumbnailsConvertor": "Converting cover to JPG",
        "FFmpegMetadata": "Writing ID3 tags",
        "EmbedThumbnail": "Embedding cover into MP3",
    },
}

STRINGS = {
    "tr": {
        "ffmpeg_missing": "[danger]✘ FFmpeg bulunamadı.[/danger] MP3 dönüşümü için gerekli.",
        "ffmpeg_hint": "[info]ffmpeg.exe'yi bu dosyanın yanına koyun veya FFmpeg kurun.[/info]",
        "main_prompt": (
            "\n[accent]❯[/accent] [info]YouTube linki (çoklu veya .txt)[/info] "
            "[muted](s: ayarlar • d: tanı • tr/en: dil • q: çıkış)[/muted]"
        ),
        "no_valid_url": "[danger]✘ Geçerli bir link bulunamadı.[/danger]",
        "item_counter": "[accent]Parça/Liste {i}/{total}[/accent]",
        "bye": "\n[muted]♪ {app} kapatılıyor. İyi dinlemeler![/muted]",
        "lang_switched": "[success]✔ Dil Türkçe (tr) olarak değiştirildi.[/success]",
        "doctor_title": "[brand]Sistem Tanı Raporu[/brand]",
        "col_component": "Bileşen",
        "col_status": "Durum",
        "col_detail": "Detay",
        "status_ready": "[success]✔ Hazır[/success]",
        "status_missing": "[danger]✘ Eksik[/danger]",
        "status_warn": "[warning]⚠ Yok[/warning]",
        "status_exists": "[success]✔ Mevcut[/success]",
        "status_will_create": "[info]• Oluşturulacak[/info]",
        "status_active": "[info]• Aktif[/info]",
        "status_off": "[muted]• Kapalı[/muted]",
        "unknown": "bilinmiyor",
        "not_found": "Bulunamadı",
        "js_runtime": "JS Çalışma Zamanı",
        "js_hint_short": "Deno/Node önerilir (https://deno.com/)",
        "out_folder": "İndirme Klasörü",
        "cookies": "Tarayıcı Çerezi",
        "cookies_unused": "Kullanılmıyor",
        "invalid_url": "[danger]✘ Geçersiz URL:[/danger] {url}\n  youtube.com, youtu.be veya music.youtube.com linki girin.",
        "playlist_confirm": "[info]Bu video bir oynatma listesinin parçası. [bold]Tüm liste[/bold] indirilsin mi?[/info]",
        "probing": "[info]Medya bilgileri alınıyor...[/info]",
        "empty_resp": "Boş yanıt",
        "probe_failed": "[danger]✘ Bilgi alınamadı:[/danger] {err}",
        "trying_client": "[warning]Alternatif istemci deneniyor ({client})...[/warning]",
        "unknown_title": "Bilinmeyen",
        "unknown_channel": "Bilinmeyen kanal",
        "lbl_title": "Başlık",
        "lbl_channel": "Kanal",
        "lbl_tracks": "Parça Sayısı",
        "tracks_val": "{count} parça",
        "head_playlist": "Oynatma Listesi Bulundu",
        "lbl_duration": "Süre",
        "head_video": "Video Bulundu",
        "cover_on": "[success]Açık (JPG)[/success]",
        "cover_off": "[muted]Kapalı[/muted]",
        "lbl_output": "Çıktı",
        "output_val": "{q} kbps MP3  •  Kapak: {cover}",
        "mkdir_err": "[danger]✘ Klasör oluşturulamadı:[/danger] {err}",
        "retry_client": "[warning]Yedek istemci ({client}) deneniyor...[/warning]",
        "connecting": "[info]Bağlanıyor...[/info]",
        "cancelled": "\n[warning]İndirme kullanıcı tarafından iptal edildi.[/warning]",
        "unexpected_err": "\n[danger]✘ Beklenmedik hata:[/danger] {err}",
        "downloading": "İndiriliyor",
        "converting": "Dönüştürülüyor",
        "no_new_files": "[warning]Yeni dosya oluşturulmadı (parçalar zaten arşivde olabilir veya indirilemedi).[/warning]",
        "failed_count": "[warning]⚠ {failed} parça indirilemedi.[/warning]",
        "done_title": "[success]✔ İndirme Tamamlandı ({count} dosya)[/success]",
        "col_file": "Dosya",
        "col_size": "Boyut",
        "total_label": "Toplam",
        "err_header": "\n[danger]✘ İndirme hatası[/danger]",
        "err_ffmpeg": "[warning]FFmpeg sorunu.[/warning] ffmpeg.exe'yi script'in yanına koyun veya imageio-ffmpeg paketini güncelleyin.",
        "err_age": "[warning]Yaş doğrulaması gerekiyor.[/warning] Ayarlardan tarayıcı çerezlerini seçin; YouTube'a o tarayıcıda giriş yapmış olmalısınız.",
        "err_bot": "[warning]YouTube oturum/doğrulama istiyor.[/warning] Ayarlar > çerezler bölümünden giriş yaptığınız tarayıcıyı seçin.",
        "err_403": "[warning]YouTube erişimi HTTP 403 ile engelledi.[/warning] yt-dlp'yi güncelleyin veya Ayarlar'dan tarayıcı çerezlerini deneyin.",
        "err_private": "[warning]Video gizli (private).[/warning] Erişim izniniz olan hesapla çerez kullanın.",
        "err_geo": "[warning]Video ülke/bölge kısıtlamalı.[/warning]",
        "err_unavail": "[warning]Video kullanılamıyor.[/warning] Silinmiş, gizli, bölge kısıtlı veya geçici erişim engeli olabilir.",
        "err_net": "[warning]Bağlantı sorunu.[/warning] İnternet/DNS bağlantınızı kontrol edin.",
        "err_other": "[warning]Tanımlanamayan yt-dlp hatası.[/warning]",
        "err_js_tip": "[muted]İpucu:[/muted] Deno/Node JS çalışma zamanı bulunamadı. Tam YouTube uyumu için Deno kurmanız önerilir: https://deno.com/",
        "err_raw": "[muted]Gerçek hata:[/muted] {msg}",
        "banner_sub": "[info]  YouTube & YouTube Music → Etiketli, Kapaklı MP3[/info]",
        "badge_cover_on": "[success]Kapak: Açık[/success]",
        "badge_cover_off": "[muted]Kapak: Kapalı[/muted]",
        "badge_cookie_on": "[info]Çerez: {b}[/info]",
        "badge_cookie_off": "[muted]Çerez: Yok[/muted]",
        "badge_js_on": "[success]JS: {rt}[/success]",
        "badge_js_off": "[warning]JS: Yok[/warning]",
        "badge_lang": "[info]Dil: TR[/info]",
        "lbl_folder": "Klasör",
        "settings_title": "[accent]Ayarlar[/accent]",
        "set_opt_quality": "MP3 Kalitesi",
        "set_opt_cover": "Kapak Gömme",
        "set_opt_dir": "İndirme Klasörü",
        "set_opt_cookies": "Tarayıcı Çerezi",
        "set_opt_lang": "Dil / Language",
        "set_val_on": "[success]Açık[/success]",
        "set_val_off": "[muted]Kapalı[/muted]",
        "set_val_none": "[muted]Yok[/muted]",
        "set_prompt": "[info]Değiştirmek istediğiniz numara (1-5)[/info] [muted](tr/en: dil • Enter/0: geri)[/muted]",
        "set_invalid": "[warning]Geçersiz seçim. 1-5 arası bir numara girin veya Enter'a basın.[/warning]",
        "ask_quality": "MP3 kalitesi (kbps)",
        "ask_cover": "Kapak fotoğrafı MP3'e gömülsün mü?",
        "ask_dir": "İndirme klasörü",
        "ask_browser": "Çerezler için tarayıcı (- = kullanma)",
        "ask_lang": "Dil seçin (tr = Türkçe, en = English)",
        "settings_saved": "[success]✔ Ayar kaydedildi.[/success]",
    },
    "en": {
        "ffmpeg_missing": "[danger]✘ FFmpeg not found.[/danger] Required for MP3 conversion.",
        "ffmpeg_hint": "[info]Place ffmpeg beside this script or install FFmpeg on your PATH.[/info]",
        "main_prompt": (
            "\n[accent]❯[/accent] [info]YouTube link (multiple or .txt)[/info] "
            "[muted](s: settings • d: doctor • tr/en: lang • q: quit)[/muted]"
        ),
        "no_valid_url": "[danger]✘ No valid YouTube link found.[/danger]",
        "item_counter": "[accent]Item {i}/{total}[/accent]",
        "bye": "\n[muted]♪ Closing {app}. Enjoy your music![/muted]",
        "lang_switched": "[success]✔ Language switched to English (en).[/success]",
        "doctor_title": "[brand]System Diagnostics[/brand]",
        "col_component": "Component",
        "col_status": "Status",
        "col_detail": "Details",
        "status_ready": "[success]✔ Ready[/success]",
        "status_missing": "[danger]✘ Missing[/danger]",
        "status_warn": "[warning]⚠ None[/warning]",
        "status_exists": "[success]✔ Exists[/success]",
        "status_will_create": "[info]• Will create[/info]",
        "status_active": "[info]• Active[/info]",
        "status_off": "[muted]• Off[/muted]",
        "unknown": "unknown",
        "not_found": "Not found",
        "js_runtime": "JS Runtime",
        "js_hint_short": "Deno/Node recommended (https://deno.com/)",
        "out_folder": "Output Folder",
        "cookies": "Browser Cookies",
        "cookies_unused": "Not used",
        "invalid_url": "[danger]✘ Invalid URL:[/danger] {url}\n  Enter a youtube.com, youtu.be, or music.youtube.com link.",
        "playlist_confirm": "[info]This video belongs to a playlist. Download the [bold]entire playlist[/bold]?[/info]",
        "probing": "[info]Fetching media info...[/info]",
        "empty_resp": "Empty response",
        "probe_failed": "[danger]✘ Could not fetch info:[/danger] {err}",
        "trying_client": "[warning]Trying fallback client ({client})...[/warning]",
        "unknown_title": "Unknown",
        "unknown_channel": "Unknown channel",
        "lbl_title": "Title",
        "lbl_channel": "Channel",
        "lbl_tracks": "Tracks",
        "tracks_val": "{count} tracks",
        "head_playlist": "Playlist Found",
        "lbl_duration": "Duration",
        "head_video": "Video Found",
        "cover_on": "[success]On (JPG)[/success]",
        "cover_off": "[muted]Off[/muted]",
        "lbl_output": "Output",
        "output_val": "{q} kbps MP3  •  Cover: {cover}",
        "mkdir_err": "[danger]✘ Could not create folder:[/danger] {err}",
        "retry_client": "[warning]Trying fallback client ({client})...[/warning]",
        "connecting": "[info]Connecting...[/info]",
        "cancelled": "\n[warning]Download cancelled by user.[/warning]",
        "unexpected_err": "\n[danger]✘ Unexpected error:[/danger] {err}",
        "downloading": "Downloading",
        "converting": "Converting",
        "no_new_files": "[warning]No new files created (tracks may already be archived or failed).[/warning]",
        "failed_count": "[warning]⚠ {failed} track(s) failed to download.[/warning]",
        "done_title": "[success]✔ Download Complete ({count} file(s))[/success]",
        "col_file": "File",
        "col_size": "Size",
        "total_label": "Total",
        "err_header": "\n[danger]✘ Download error[/danger]",
        "err_ffmpeg": "[warning]FFmpeg issue.[/warning] Place ffmpeg beside the script or update imageio-ffmpeg.",
        "err_age": "[warning]Age verification required.[/warning] Select browser cookies in Settings and sign in to YouTube there.",
        "err_bot": "[warning]YouTube requested sign-in/verification.[/warning] Choose your signed-in browser under Settings > Cookies.",
        "err_403": "[warning]YouTube blocked access with HTTP 403.[/warning] Update yt-dlp or try browser cookies in Settings.",
        "err_private": "[warning]Video is private.[/warning] Use cookies from an account with access.",
        "err_geo": "[warning]Video is geo-restricted in your region.[/warning]",
        "err_unavail": "[warning]Video is unavailable.[/warning] It may be deleted, private, geo-blocked, or temporarily restricted.",
        "err_net": "[warning]Connection issue.[/warning] Check your internet or DNS connection.",
        "err_other": "[warning]Unclassified yt-dlp error.[/warning]",
        "err_js_tip": "[muted]Tip:[/muted] No Deno/Node JS runtime found. Installing Deno is recommended for full YouTube support: https://deno.com/",
        "err_raw": "[muted]Raw error:[/muted] {msg}",
        "banner_sub": "[info]  YouTube & YouTube Music → Tagged, Cover-Embedded MP3[/info]",
        "badge_cover_on": "[success]Cover: On[/success]",
        "badge_cover_off": "[muted]Cover: Off[/muted]",
        "badge_cookie_on": "[info]Cookies: {b}[/info]",
        "badge_cookie_off": "[muted]Cookies: None[/muted]",
        "badge_js_on": "[success]JS: {rt}[/success]",
        "badge_js_off": "[warning]JS: None[/warning]",
        "badge_lang": "[info]Lang: EN[/info]",
        "lbl_folder": "Folder",
        "settings_title": "[accent]Settings[/accent]",
        "set_opt_quality": "MP3 Quality",
        "set_opt_cover": "Embed Cover Art",
        "set_opt_dir": "Output Folder",
        "set_opt_cookies": "Browser Cookies",
        "set_opt_lang": "Language / Dil",
        "set_val_on": "[success]On[/success]",
        "set_val_off": "[muted]Off[/muted]",
        "set_val_none": "[muted]None[/muted]",
        "set_prompt": "[info]Select option to change (1-5)[/info] [muted](tr/en: lang • Enter/0: back)[/muted]",
        "set_invalid": "[warning]Invalid choice. Enter 1-5 or press Enter to go back.[/warning]",
        "ask_quality": "MP3 quality (kbps)",
        "ask_cover": "Embed cover art into MP3?",
        "ask_dir": "Output folder",
        "ask_browser": "Browser for cookies (- = none)",
        "ask_lang": "Select language (tr = Türkçe, en = English)",
        "settings_saved": "[success]✔ Setting saved.[/success]",
    },
}


# ===========================
# OTOMATİK KÜTÜPHANE KURULUMU
# ===========================
def _venv_python() -> Path:
    return VENV_DIR / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _in_venv() -> bool:
    try:
        return Path(sys.prefix).resolve() == VENV_DIR.resolve()
    except OSError:
        return False


def _missing() -> list[str]:
    return [pkg for mod, pkg in REQUIRED.items() if importlib.util.find_spec(mod) is None]


def _pip_install(python: str | Path, packages: list[str], upgrade: bool = False) -> subprocess.CompletedProcess:
    cmd = [str(python), "-m", "pip", "install", "--disable-pip-version-check", "--quiet"]
    if upgrade:
        cmd.append("--upgrade")
    return subprocess.run(cmd + packages, capture_output=True, text=True)


def _relaunch(python: str | Path, extra_env: Optional[dict[str, str]] = None) -> None:
    env = dict(os.environ, **(extra_env or {}))
    code = subprocess.call([str(python), str(Path(__file__).resolve()), *sys.argv[1:]], env=env)
    sys.exit(code)


def bootstrap() -> None:
    """Eksik paketleri kurar. Gerekirse yerel sanal ortam kullanır."""
    missing = _missing()
    if not missing:
        return

    if not _in_venv() and _venv_python().exists():
        _relaunch(_venv_python())

    print(f"[{APP_NAME}] Eksik kütüphaneler kuruluyor / Installing packages: {', '.join(missing)}")

    if importlib.util.find_spec("pip") is None:
        subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade"], capture_output=True)

    result = _pip_install(sys.executable, missing)

    if result.returncode != 0:
        err = (result.stderr or "").lower()
        if "externally-managed" in err or "externally managed" in err:
            print(f"[{APP_NAME}] Sistem Python'u korumalı; yerel sanal ortam oluşturuluyor...")
            import venv

            venv.EnvBuilder(with_pip=True, clear=False).create(VENV_DIR)
            result = _pip_install(_venv_python(), missing)
            if result.returncode == 0:
                _relaunch(_venv_python())
        print(result.stderr or "Unknown installation error.")
        sys.exit(f"Kurulum başarısız / Install failed: pip install {' '.join(missing)}")

    importlib.invalidate_caches()
    if _missing():
        sys.exit("Modüller yüklenemedi / Modules could not be loaded. Programı yeniden başlatın.")
    print(f"[{APP_NAME}] Kurulum tamamlandı / Setup complete.\n")


def _version_tuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v))


def auto_update_ytdlp() -> None:
    """yt-dlp'yi günde en fazla 1 kez kontrol eder ve yeniyse günceller."""
    if "--no-update" in sys.argv or "--version" in sys.argv or os.environ.get("KASET_UPDATED"):
        return
    try:
        if UPDATE_STAMP.exists() and time.time() - UPDATE_STAMP.stat().st_mtime < 86400:
            return

        from importlib.metadata import version

        installed = version("yt-dlp")
        with urllib.request.urlopen("https://pypi.org/pypi/yt-dlp/json", timeout=2.5) as r:
            latest = json.load(r)["info"]["version"]

        UPDATE_STAMP.touch()

        if _version_tuple(latest) > _version_tuple(installed):
            print(f"[{APP_NAME}] yt-dlp: {installed} -> {latest}")
            if _pip_install(sys.executable, ["yt-dlp[default]"], upgrade=True).returncode == 0:
                _relaunch(sys.executable, {"KASET_UPDATED": "1"})
    except SystemExit:
        raise
    except Exception:
        pass


bootstrap()
auto_update_ytdlp()

# --- Üçüncü parti importlar (bootstrap'tan SONRA) ---
import yt_dlp  # noqa: E402
from rich import box  # noqa: E402
from rich.console import Console  # noqa: E402
from rich.markup import escape  # noqa: E402
from rich.panel import Panel  # noqa: E402
from rich.progress import (  # noqa: E402
    BarColumn,
    DownloadColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)
from rich.prompt import Confirm, Prompt  # noqa: E402
from rich.table import Table  # noqa: E402
from rich.theme import Theme  # noqa: E402

THEME = Theme({
    "info": "cyan",
    "warning": "bold yellow",
    "danger": "bold red",
    "success": "bold green",
    "accent": "bold magenta",
    "brand": "bold bright_cyan",
    "muted": "dim white",
    "path": "bold blue",
    "title": "bold white",
})


# ===========================
# AYARLAR (kalıcı)
# ===========================
@dataclass
class Settings:
    quality: str = "320"
    embed_cover: bool = True
    out_dir: str = str(APP_DIR / "Downloads")
    cookies_browser: str = ""
    lang: str = "tr"

    @classmethod
    def load(cls) -> "Settings":
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            valid = {f.name for f in fields(cls)}
            s = cls(**{k: v for k, v in data.items() if k in valid})
            if s.quality not in QUALITIES:
                s.quality = "320"
            if s.cookies_browser not in BROWSERS:
                s.cookies_browser = ""
            if s.lang not in LANGS:
                s.lang = "tr"
            return s
        except Exception:
            return cls()

    def save(self) -> None:
        try:
            CONFIG_FILE.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


class QuietLogger:
    """yt-dlp çıktısını bastırır, hata ve önemli uyarıları toplar."""

    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def debug(self, msg: str) -> None:
        pass

    def info(self, msg: str) -> None:
        pass

    def warning(self, msg: str) -> None:
        self.warnings.append(str(msg))

    def error(self, msg: str) -> None:
        self.errors.append(str(msg))


# ===========================
# YARDIMCI FONKSİYONLAR
# ===========================
def resolve_ffmpeg() -> Optional[str]:
    """FFmpeg yürütülebilir dosyasının tam yolunu döndürür."""
    for name in ("ffmpeg.exe", "ffmpeg"):
        local = APP_DIR / name
        if local.is_file():
            return str(local)
    system = shutil.which("ffmpeg")
    if system:
        return system
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def detect_js_runtime() -> Optional[tuple[str, str]]:
    """YouTube JS zorlukları için kurulu çalışma zamanını (deno/node/bun) bulur."""
    for rt in ("deno", "node", "bun"):
        path = shutil.which(rt)
        if path:
            return rt, path
    return None


def is_valid_url(url: str) -> bool:
    try:
        p = urlparse(url.strip())
        host = (p.hostname or "").lower().removeprefix("www.")
        return p.scheme in ("http", "https") and host in VALID_HOSTS and bool(p.path.strip("/"))
    except Exception:
        return False


def extract_urls(text: str) -> list[str]:
    """Metinden veya .txt dosyasından linkleri ayıklar (sıra korunur, tekrarlar atılır)."""
    cleaned = text.strip()
    if cleaned.startswith("& "):
        cleaned = cleaned[2:].strip()
    cleaned = cleaned.strip('"').strip("'")

    try:
        path = Path(cleaned).expanduser()
        if cleaned and path.is_file():
            text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        pass

    found = re.findall(r"""https?://[^\s,;<>"']+""", text)
    return list(dict.fromkeys(found))


def fmt_time(seconds: Optional[float]) -> str:
    if not seconds or seconds < 0:
        return "--:--"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def fmt_size(num_bytes: float) -> str:
    for unit in ("B", "KB", "MB"):
        if num_bytes < 1024:
            return f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024
    return f"{num_bytes:.1f} GB"


def collect_files(info: Optional[dict]) -> list[Path]:
    """İndirme sonucundaki nihai MP3 yollarını toplar (playlist dahil)."""
    files: list[Path] = []
    if not info:
        return files
    if info.get("entries") is not None:
        for entry in info["entries"]:
            files.extend(collect_files(entry))
        return files
    for rd in info.get("requested_downloads") or []:
        fp = rd.get("filepath")
        if fp:
            p = Path(fp)
            if not p.exists():
                p = p.with_suffix(".mp3")
            files.append(p)
    return files


def _is_retryable_yt_error(msg: str) -> bool:
    low = msg.lower()
    if any(x in low for x in ("private", "urlopen", "timed out", "getaddrinfo", "connection", "ffmpeg")):
        return False
    return any(
        x in low
        for x in (
            "403",
            "forbidden",
            "unavailable",
            "not available",
            "sign in",
            "not a bot",
            "requested format",
            "signature",
            "nsig",
        )
    )


# ===========================
# ANA UYGULAMA
# ===========================
class Kaset:
    def __init__(self, settings: Settings) -> None:
        self.s = settings
        self.console = Console(theme=THEME)
        self.ffmpeg = resolve_ffmpeg()
        self.js_runtime = detect_js_runtime()
        self._progress: Optional[Progress] = None
        self._task = None
        self._lock = threading.Lock()
        self._hook_files: list[Path] = []

    def _t(self, key: str, **kwargs: object) -> str:
        lang = self.s.lang if self.s.lang in STRINGS else "tr"
        text = STRINGS[lang][key]
        return text.format(**kwargs) if kwargs else text

    def _set_lang(self, lang: str, refresh_banner: bool = True) -> None:
        self.s.lang = lang
        self.s.save()
        if refresh_banner:
            self._banner()
        self.console.print(self._t("lang_switched"))

    # ---------- Ana döngü ----------
    def run(self, urls: list[str], force_playlist: bool = False) -> int:
        if not self.ffmpeg:
            self.console.print(self._t("ffmpeg_missing"))
            self.console.print(self._t("ffmpeg_hint"))
            return 1

        if urls:
            ok = [self.process(u, force_playlist) for u in urls]
            return 0 if all(ok) else 1

        self._banner()
        while True:
            try:
                raw = Prompt.ask(self._t("main_prompt"), console=self.console).strip()
            except (KeyboardInterrupt, EOFError):
                break

            low = raw.lower()
            if low in ("q", "quit", "exit", "çıkış", "cikis"):
                break
            if low in ("tr", "en"):
                self._set_lang(low)
                continue
            if low in ("s", "ayarlar", "settings"):
                self._settings_menu()
                continue
            if low in ("d", "doctor", "tanı", "tani", "durum"):
                self.run_doctor()
                continue
            if not raw:
                continue

            parsed_urls = extract_urls(raw)
            if not parsed_urls:
                self.console.print(self._t("no_valid_url"))
                continue

            for i, u in enumerate(parsed_urls, 1):
                if len(parsed_urls) > 1:
                    self.console.rule(self._t("item_counter", i=i, total=len(parsed_urls)))
                self.process(u)

        self.console.print(self._t("bye", app=APP_NAME))
        return 0

    # ---------- Sistem Tanı ----------
    def run_doctor(self) -> None:
        from importlib.metadata import version

        try:
            ytdlp_ver = version("yt-dlp")
        except Exception:
            ytdlp_ver = getattr(yt_dlp.version, "__version__", self._t("unknown"))

        out_path = Path(self.s.out_dir).expanduser()
        table = Table(
            box=box.ROUNDED,
            border_style="brand",
            title=self._t("doctor_title"),
            expand=False,
        )
        table.add_column(self._t("col_component"), style="title")
        table.add_column(self._t("col_status"))
        table.add_column(self._t("col_detail"), style="muted", overflow="fold")

        table.add_row("Python", self._t("status_ready"), sys.version.split()[0])
        table.add_row("yt-dlp", self._t("status_ready"), ytdlp_ver)
        table.add_row(
            "FFmpeg",
            self._t("status_ready") if self.ffmpeg else self._t("status_missing"),
            self.ffmpeg or self._t("not_found"),
        )
        table.add_row(
            self._t("js_runtime"),
            self._t("status_ready") if self.js_runtime else self._t("status_warn"),
            f"{self.js_runtime[0]} ({self.js_runtime[1]})"
            if self.js_runtime
            else self._t("js_hint_short"),
        )
        table.add_row(
            self._t("out_folder"),
            self._t("status_exists") if out_path.exists() else self._t("status_will_create"),
            str(out_path),
        )
        table.add_row(
            self._t("cookies"),
            self._t("status_active") if self.s.cookies_browser else self._t("status_off"),
            self.s.cookies_browser or self._t("cookies_unused"),
        )
        self.console.print(table)

    # ---------- Tek link işleme ----------
    def process(self, url: str, force_playlist: bool = False) -> bool:
        if not is_valid_url(url):
            self.console.print(self._t("invalid_url", url=escape(url)))
            return False

        playlist = force_playlist or self._detect_playlist(url)
        info = self._probe(url, playlist)
        if info is None:
            return False

        self._show_info(info, playlist)
        return self._download(url, playlist)

    def _detect_playlist(self, url: str) -> bool:
        p = urlparse(url)
        qs = parse_qs(p.query)
        host = (p.hostname or "").lower().removeprefix("www.")
        if p.path.rstrip("/") == "/playlist" and "list" in qs:
            return True
        if "list" in qs and ("v" in qs or host == "youtu.be"):
            return Confirm.ask(self._t("playlist_confirm"), default=False, console=self.console)
        return False

    # ---------- yt-dlp seçenekleri ----------
    def _base_opts(
        self,
        playlist: bool,
        logger: QuietLogger,
        player_clients: Optional[list[str]] = None,
    ) -> dict:
        opts: dict = {
            "quiet": True,
            "no_warnings": True,
            "no_color": True,
            "logger": logger,
            "noplaylist": not playlist,
            "socket_timeout": 15,
            "retries": 5,
            "fragment_retries": 5,
            "extractor_retries": 3,
            "ffmpeg_location": self.ffmpeg,
        }
        if self.js_runtime:
            rt_name, rt_path = self.js_runtime
            opts["js_runtimes"] = {rt_name: {"path": rt_path}}
        if player_clients:
            opts["extractor_args"] = {"youtube": {"player_client": player_clients}}
        if self.s.cookies_browser:
            opts["cookiesfrombrowser"] = (self.s.cookies_browser,)
        return opts

    def _probe(self, url: str, playlist: bool) -> Optional[dict]:
        logger = QuietLogger()
        opts = self._base_opts(playlist, logger)
        opts.update({"skip_download": True, "extract_flat": "in_playlist"})

        with self.console.status(self._t("probing"), spinner="dots", spinner_style="accent"):
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                if not info:
                    raise ValueError(self._t("empty_resp"))
                return info
            except yt_dlp.utils.DownloadError as e:
                last_err = str(e)
            except Exception as e:
                self.console.print(self._t("probe_failed", err=escape(str(e))))
                return None

        if _is_retryable_yt_error(last_err):
            for clients in FALLBACK_CLIENTS:
                retry_logger = QuietLogger()
                retry_opts = self._base_opts(playlist, retry_logger, player_clients=clients)
                retry_opts.update({"skip_download": True, "extract_flat": "in_playlist"})
                with self.console.status(
                    self._t("trying_client", client=clients[0]),
                    spinner="dots",
                    spinner_style="warning",
                ):
                    try:
                        with yt_dlp.YoutubeDL(retry_opts) as ydl:
                            info = ydl.extract_info(url, download=False)
                        if info:
                            return info
                    except Exception:
                        continue

        self._explain_error(last_err, logger.errors)
        return None

    def _show_info(self, info: dict, playlist: bool) -> None:
        title = escape((info.get("title") or self._t("unknown_title"))[:80])
        who = escape(info.get("uploader") or info.get("channel") or self._t("unknown_channel"))

        grid = Table.grid(padding=(0, 2))
        grid.add_column(style="muted", justify="right")
        grid.add_column(style="title")

        grid.add_row(self._t("lbl_title"), title)
        grid.add_row(self._t("lbl_channel"), who)
        if playlist and info.get("entries") is not None:
            entries = info["entries"] if isinstance(info["entries"], list) else list(info["entries"])
            count = info.get("playlist_count") or len(entries)
            grid.add_row(self._t("lbl_tracks"), self._t("tracks_val", count=count))
            head = self._t("head_playlist")
        else:
            grid.add_row(self._t("lbl_duration"), fmt_time(info.get("duration")))
            head = self._t("head_video")

        cover_txt = self._t("cover_on") if self.s.embed_cover else self._t("cover_off")
        grid.add_row(self._t("lbl_output"), self._t("output_val", q=self.s.quality, cover=cover_txt))

        self.console.print(
            Panel(
                grid,
                title=f"[accent]♪ {head}[/accent]",
                border_style="accent",
                box=box.ROUNDED,
                expand=False,
            )
        )

    def _build_opts(
        self,
        out_dir: Path,
        playlist: bool,
        logger: QuietLogger,
        player_clients: Optional[list[str]] = None,
    ) -> dict:
        if playlist:
            tmpl = "%(playlist_title|Playlist)s/%(playlist_index|0)02d - %(title)s.%(ext)s"
        else:
            tmpl = "%(title)s.%(ext)s"

        pps: list[dict] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": self.s.quality,
            },
        ]
        if self.s.embed_cover:
            pps.append({"key": "FFmpegThumbnailsConvertor", "format": "jpg"})
        pps.append({"key": "FFmpegMetadata", "add_metadata": True, "add_chapters": False})
        if self.s.embed_cover:
            pps.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})

        opts = self._base_opts(playlist, logger, player_clients=player_clients)
        opts.update({
            "format": "bestaudio/best",
            "outtmpl": str(out_dir / tmpl),
            "postprocessors": pps,
            "writethumbnail": self.s.embed_cover,
            "windowsfilenames": True,
            "trim_file_name": 150,
            "concurrent_fragment_downloads": 4,
            "progress_hooks": [self._on_progress],
            "postprocessor_hooks": [self._on_postprocess],
        })
        if playlist:
            opts["ignoreerrors"] = "only_download"
            opts["download_archive"] = str(out_dir / ".archive.txt")
        return opts

    # ---------- İndirme ----------
    def _download(self, url: str, playlist: bool) -> bool:
        out_dir = Path(self.s.out_dir).expanduser()
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self.console.print(self._t("mkdir_err", err=escape(str(e))))
            return False

        self._hook_files = []
        attempts: list[Optional[list[str]]] = [None, *FALLBACK_CLIENTS]
        info = None
        last_error = ""
        last_logger_errors: list[str] = []

        for idx, clients in enumerate(attempts):
            logger = QuietLogger()
            opts = self._build_opts(out_dir, playlist, logger, player_clients=clients)
            progress = Progress(
                SpinnerColumn("dots", style="accent"),
                TextColumn("{task.description}"),
                BarColumn(bar_width=None, complete_style="accent", finished_style="success"),
                TaskProgressColumn(),
                DownloadColumn(),
                TransferSpeedColumn(),
                TimeRemainingColumn(),
                console=self.console,
                expand=True,
            )

            init_label = (
                self._t("retry_client", client=clients[0])
                if clients
                else self._t("connecting")
            )

            try:
                with progress:
                    with self._lock:
                        self._progress = progress
                        self._task = progress.add_task(init_label, total=None)
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        info = ydl.extract_info(url, download=True)
                last_logger_errors = logger.errors
                break
            except KeyboardInterrupt:
                self.console.print(self._t("cancelled"))
                return False
            except yt_dlp.utils.DownloadError as e:
                last_error = str(e)
                last_logger_errors = logger.errors
                if idx < len(attempts) - 1 and _is_retryable_yt_error(last_error):
                    continue
                self._explain_error(last_error, last_logger_errors)
                return False
            except Exception as e:
                self.console.print(self._t("unexpected_err", err=escape(str(e))))
                return False
            finally:
                with self._lock:
                    self._progress = None
                    self._task = None

        raw_files = collect_files(info) + self._hook_files
        seen: set[Path] = set()
        files: list[Path] = []
        for f in raw_files:
            resolved = f.resolve()
            if f.exists() and resolved not in seen:
                seen.add(resolved)
                files.append(f)

        self._summary(files, failed=len(last_logger_errors))
        return bool(files) or (playlist and len(last_logger_errors) == 0)

    # ---------- Hook'lar ----------
    @staticmethod
    def _prefix(info: dict) -> str:
        idx, total = info.get("playlist_index"), info.get("n_entries")
        title = escape((info.get("title") or "")[:36])
        pre = f"[accent][{idx}/{total}][/accent] " if idx and total else ""
        return f"{pre}{title}"

    def _on_progress(self, d: dict) -> None:
        with self._lock:
            if self._progress is None or self._task is None:
                return
            info = d.get("info_dict") or {}
            status = d.get("status")
            if status == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                self._progress.update(
                    self._task,
                    description=f"[info]{self._t('downloading')}[/info] {self._prefix(info)}",
                    total=total,
                    completed=d.get("downloaded_bytes") or 0,
                )
            elif status == "finished":
                self._progress.update(
                    self._task,
                    description=f"[warning]{self._t('converting')}[/warning] {self._prefix(info)}",
                )

    def _on_postprocess(self, d: dict) -> None:
        info = d.get("info_dict") or {}
        if d.get("status") == "finished":
            fp = info.get("filepath")
            if fp:
                p = Path(fp)
                if p.suffix.lower() == ".mp3" or p.with_suffix(".mp3").exists():
                    self._hook_files.append(p if p.suffix.lower() == ".mp3" else p.with_suffix(".mp3"))
            return

        if d.get("status") != "started":
            return

        pp_map = PP_LABELS.get(self.s.lang, PP_LABELS["tr"])
        label = pp_map.get(d.get("postprocessor", ""))
        if label:
            with self._lock:
                if self._progress is None or self._task is None:
                    return
                self._progress.update(
                    self._task,
                    total=None,
                    completed=0,
                    description=f"[warning]{label}[/warning] {self._prefix(info)}",
                )

    # ---------- Çıktılar ----------
    def _summary(self, files: list[Path], failed: int) -> None:
        if not files:
            self.console.print(self._t("no_new_files"))
            if failed:
                self.console.print(self._t("failed_count", failed=failed))
            return

        table = Table(
            box=box.ROUNDED,
            border_style="success",
            expand=False,
            show_footer=len(files) > 1,
            title=self._t("done_title", count=len(files)),
        )
        table.add_column("#", style="muted", justify="right")
        table.add_column(self._t("col_file"), style="title", overflow="fold", footer=self._t("total_label"))
        total_bytes = sum(f.stat().st_size for f in files)
        table.add_column(self._t("col_size"), justify="right", style="info", footer=fmt_size(total_bytes))

        for i, f in enumerate(files, 1):
            table.add_row(str(i), escape(f.name), fmt_size(f.stat().st_size))

        self.console.print(table)
        self.console.print(f"[path]📁 {escape(str(files[0].parent))}[/path]")
        if failed:
            self.console.print(self._t("failed_count", failed=failed))

    def _explain_error(self, raw: str, logger_errors: Optional[list[str]] = None) -> None:
        """Hata türünü açıklar ve yt-dlp'nin gerçek hata metnini gösterir."""
        msg = raw.lower()
        details = [x for x in (logger_errors or []) if x.strip()]

        self.console.print(self._t("err_header"))

        if "ffmpeg" in msg or "ffprobe" in msg:
            self.console.print(self._t("err_ffmpeg"))
        elif "confirm your age" in msg or "age-restricted" in msg or "age restricted" in msg:
            self.console.print(self._t("err_age"))
        elif "not a bot" in msg or "sign in" in msg or "login required" in msg:
            self.console.print(self._t("err_bot"))
        elif "403" in msg or "forbidden" in msg:
            self.console.print(self._t("err_403"))
        elif "private" in msg:
            self.console.print(self._t("err_private"))
        elif any(
            x in msg
            for x in (
                "not available in your country",
                "not available in your region",
                "geo restricted",
                "georestricted",
                "country restriction",
            )
        ):
            self.console.print(self._t("err_geo"))
        elif "unavailable" in msg or "not available" in msg or "video is unavailable" in msg:
            self.console.print(self._t("err_unavail"))
        elif "urlopen" in msg or "timed out" in msg or "getaddrinfo" in msg or "connection" in msg:
            self.console.print(self._t("err_net"))
        else:
            self.console.print(self._t("err_other"))

        if not self.js_runtime:
            self.console.print(self._t("err_js_tip"))

        if raw.strip():
            self.console.print(self._t("err_raw", msg=escape(raw[:1000])))
        for item in details[-5:]:
            self.console.print(f"[muted]yt-dlp:[/muted] {escape(item[:500])}")

    def _banner(self) -> None:
        self.console.clear()
        cover_badge = self._t("badge_cover_on") if self.s.embed_cover else self._t("badge_cover_off")
        cookie_badge = (
            self._t("badge_cookie_on", b=self.s.cookies_browser)
            if self.s.cookies_browser
            else self._t("badge_cookie_off")
        )
        js_badge = (
            self._t("badge_js_on", rt=self.js_runtime[0])
            if self.js_runtime
            else self._t("badge_js_off")
        )
        lang_badge = self._t("badge_lang")

        body = (
            f"[brand]  ▂▄▆█  {APP_NAME.upper()}  █▆▄▂[/brand]  [muted]v{VERSION}[/muted]\n"
            f"{self._t('banner_sub')}\n\n"
            f"  [title]{self.s.quality} kbps[/title]  •  {cover_badge}  •  {cookie_badge}  •  {js_badge}  •  {lang_badge}\n"
            f"  [muted]{self._t('lbl_folder')}:[/muted] [path]{escape(self.s.out_dir)}[/path]"
        )
        self.console.print(
            Panel(
                body,
                border_style="brand",
                box=box.DOUBLE_EDGE,
                padding=(1, 3),
                expand=False,
            )
        )

    # ---------- Ayarlar ----------
    def _render_settings_table(self) -> None:
        table = Table(box=box.ROUNDED, border_style="info", title=self._t("settings_title"), expand=False)
        table.add_column("#", style="accent", justify="right")
        table.add_column(self._t("col_component"), style="title")
        table.add_column(self._t("col_detail"))

        cover_val = self._t("set_val_on") if self.s.embed_cover else self._t("set_val_off")
        cookie_val = f"[info]{self.s.cookies_browser}[/info]" if self.s.cookies_browser else self._t("set_val_none")
        lang_val = "[info]Türkçe (tr)[/info]" if self.s.lang == "tr" else "[info]English (en)[/info]"

        table.add_row("1", self._t("set_opt_quality"), f"[title]{self.s.quality} kbps[/title]")
        table.add_row("2", self._t("set_opt_cover"), cover_val)
        table.add_row("3", self._t("set_opt_dir"), f"[path]{escape(self.s.out_dir)}[/path]")
        table.add_row("4", self._t("set_opt_cookies"), cookie_val)
        table.add_row("5", self._t("set_opt_lang"), lang_val)
        self.console.print(table)

    def _settings_menu(self) -> None:
        c = self.console
        while True:
            self._render_settings_table()
            try:
                choice = Prompt.ask(self._t("set_prompt"), default="", console=c).strip().lower()
            except (KeyboardInterrupt, EOFError):
                break

            if choice in ("", "0", "q", "b", "back", "geri"):
                break
            if choice in ("tr", "en"):
                self._set_lang(choice, refresh_banner=False)
                continue
            if choice == "1":
                self.s.quality = Prompt.ask(
                    self._t("ask_quality"),
                    choices=QUALITIES,
                    default=self.s.quality,
                    console=c,
                )
            elif choice == "2":
                self.s.embed_cover = Confirm.ask(
                    self._t("ask_cover"),
                    default=self.s.embed_cover,
                    console=c,
                )
            elif choice == "3":
                self.s.out_dir = (
                    Prompt.ask(self._t("ask_dir"), default=self.s.out_dir, console=c)
                    .strip()
                    .strip('"')
                    .strip("'")
                )
            elif choice == "4":
                browser = Prompt.ask(
                    self._t("ask_browser"),
                    choices=[b or "-" for b in BROWSERS],
                    default=self.s.cookies_browser or "-",
                    console=c,
                )
                self.s.cookies_browser = "" if browser == "-" else browser
            elif choice == "5":
                self.s.lang = Prompt.ask(
                    self._t("ask_lang"),
                    choices=LANGS,
                    default=self.s.lang,
                    console=c,
                )
            else:
                c.print(self._t("set_invalid"))
                continue

            self.s.save()
            c.print(self._t("settings_saved"))

        self._banner()


# ===========================
# GİRİŞ NOKTASI
# ===========================
def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=f"{APP_NAME} v{VERSION} - YouTube -> MP3")
    ap.add_argument("urls", nargs="*", help="YouTube links or .txt file")
    ap.add_argument("-q", "--quality", choices=QUALITIES, help="MP3 quality (kbps)")
    ap.add_argument("-o", "--output", help="Output folder")
    ap.add_argument("--no-cover", action="store_true", help="Disable cover art embedding")
    ap.add_argument("--playlist", action="store_true", help="Download entire playlist")
    ap.add_argument(
        "--cookies-from-browser",
        choices=[b for b in BROWSERS if b],
        help="Browser to extract cookies from",
    )
    ap.add_argument("--lang", choices=LANGS, help="UI language (tr or en)")
    ap.add_argument("--no-update", action="store_true", help="Skip yt-dlp auto-update check")
    ap.add_argument("--doctor", action="store_true", help="Check system & dependencies")
    ap.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION}")
    return ap.parse_args()


def main() -> int:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
            sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass

    args = parse_args()
    settings = Settings.load()
    if args.quality:
        settings.quality = args.quality
    if args.output:
        settings.out_dir = args.output
    if args.no_cover:
        settings.embed_cover = False
    if args.cookies_from_browser:
        settings.cookies_browser = args.cookies_from_browser
    if args.lang:
        settings.lang = args.lang

    app = Kaset(settings)
    if args.doctor:
        app.run_doctor()
        return 0

    urls: list[str] = []
    for item in args.urls:
        urls.extend(extract_urls(item) or [item])

    return app.run(urls, force_playlist=args.playlist)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)