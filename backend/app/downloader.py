import base64
import logging
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from yt_dlp import YoutubeDL

from .history import DownloadRecord, HistoryStore
from .models import TIMEZONE, DownloadStatus, Status

log = logging.getLogger(__name__)

_FILE_ID_RE = re.compile(r"^[0-9a-f]{32}$")

ProgressFn = Callable[[str, float | None, dict], None]


class DownloadError(Exception):
    def __init__(self, message: str, title: str | None = None):
        super().__init__(message)
        self.title = title


class FileNotAvailable(Exception):
    pass


@dataclass
class DownloadResult:
    file_id: str
    filename: str
    title: str | None

    @property
    def file_path(self) -> str:
        return f"{self.file_id}/{self.filename}"


def _now() -> datetime:
    return datetime.now(TIMEZONE).replace(tzinfo=None, microsecond=0)


class DownloadManager:
    def __init__(self, history: HistoryStore, base_dir: Path | None = None, ttl_seconds: int = 600):
        self.history = history
        self.base_dir = (base_dir or Path(tempfile.mkdtemp(prefix="yt-downloads-"))).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_seconds
        self._statuses: dict[str, DownloadStatus] = {}
        self._finished_at: dict[str, float] = {}
        self._lock = threading.Lock()
        log.info("Pasta temporária de downloads: %s", self.base_dir)


    def _set_status(self, url: str, status: Status, message: str = "") -> None:
        with self._lock:
            self._statuses[url] = DownloadStatus(status=status, message=message)

    def get_status(self, url: str) -> DownloadStatus:
        with self._lock:
            return self._statuses.get(url, DownloadStatus(status=Status.NOT_FOUND))


    def download(
        self,
        url: str,
        batch_id: str | None = None,
        keep: bool = False,
        on_progress: ProgressFn | None = None,
    ) -> DownloadResult:
        file_id = uuid.uuid4().hex
        target = self.base_dir / file_id
        target.mkdir()
        meta: dict = {}
        started, t0 = _now(), time.monotonic()

        def report(stage: str, percent: float | None) -> None:
            if on_progress is None:
                return
            try:
                on_progress(stage, percent, meta)
            except Exception:
                log.exception("Erro no callback de progresso")

        self._set_status(url, Status.STARTING, "Download starting")
        try:
            self._set_status(url, Status.IN_PROGRESS, "Download in progress")
            log.info("Baixando %s em %s", url, target)
            self._run_ytdlp(url, target, meta, report)

            mp3s = sorted(target.glob("*.mp3"))
            if not mp3s:
                raise DownloadError("MP3 file not found after download")
        except Exception as exc:
            shutil.rmtree(target, ignore_errors=True)
            message = _short_error(exc)
            log.exception("Falha no download de %s", url)
            self._set_status(url, Status.FAILED, message)
            self._record(url, meta, started, t0, Status.FAILED, batch_id, error=message)
            raise DownloadError(message, title=meta.get("title")) from exc

        mp3 = mp3s[0]
        self._record(url, meta, started, t0, Status.COMPLETED, batch_id, size=mp3.stat().st_size)
        if not keep:
            self.release([file_id])
        self._set_status(url, Status.COMPLETED, "Download completed successfully")
        log.info("Download concluído: %s", mp3)
        return DownloadResult(file_id=file_id, filename=mp3.name, title=meta.get("title"))

    def _record(self, url, meta, started, t0, status, batch_id, size=None, error=None) -> None:
        try:
            self.history.add(DownloadRecord(
                started_at=started,
                finished_at=_now(),
                url=url,
                status=status.value,
                elapsed_seconds=round(time.monotonic() - t0, 2),
                video_id=meta.get("video_id"),
                title=meta.get("title"),
                duration_seconds=meta.get("duration"),
                size_bytes=size,
                error=error,
                batch_id=batch_id,
            ))
        except Exception:
            log.exception("Não foi possível gravar o histórico de %s", url)

    def _run_ytdlp(self, url: str, target: Path, meta: dict, report: Callable[[str, float | None], None]) -> None:
        def on_download(d: dict) -> None:
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                done = d.get("downloaded_bytes") or 0
                if total:
                    report("baixando", min(done / total * 100, 100.0))
                elif d.get("fragment_count"):
                    report("baixando", min((d.get("fragment_index") or 0) / d["fragment_count"] * 100, 100.0))
                else:
                    report("baixando", None)
            elif d.get("status") == "finished":
                report("baixando", 100.0)

        def on_postprocess(d: dict) -> None:
            if d.get("status") == "started" and d.get("postprocessor") == "ExtractAudio":
                report("convertendo", None)

        options = {
            "progress_hooks": [on_download],
            "postprocessor_hooks": [on_postprocess],
            "format": "bestaudio/best",
            "outtmpl": str(target / "%(title)s.%(ext)s"),
            "restrictfilenames": True,
            "noplaylist": True,
            "overwrites": True,
            "retries": 10,
            "fragment_retries": 10,
            "extractor_retries": 3,
            "socket_timeout": 30,
            "quiet": True,
            "noprogress": True,
            "logger": _YtdlpLogger(),
            "js_runtimes": {"deno": {}, "node": {}},
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "0"}
            ],
        }
        ffmpeg = os.getenv("FFMPEG_LOCATION")
        if ffmpeg:
            options["ffmpeg_location"] = ffmpeg

        with cookie_file() as cookies:
            if cookies:
                options["cookiefile"] = cookies
            with YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=False)
                meta.update(title=info.get("title"), video_id=info.get("id"), duration=info.get("duration"))
                report("baixando", 0.0)
                ydl.process_ie_result(info, download=True)

    def resolve_file(self, file_id: str, filename: str) -> Path:
        if not _FILE_ID_RE.match(file_id) or Path(filename).name != filename:
            raise FileNotAvailable("File not found")
        path = (self.base_dir / file_id / filename).resolve()
        if not path.is_relative_to(self.base_dir) or not path.is_file():
            raise FileNotAvailable("File not found")
        return path

    def release(self, file_ids: list[str]) -> None:
        now = time.time()
        with self._lock:
            for fid in file_ids:
                self._finished_at[fid] = now

    def cleanup(self) -> None:
        cutoff = time.time() - self.ttl_seconds
        with self._lock:
            expired = [fid for fid, ts in self._finished_at.items() if ts < cutoff]
            for fid in expired:
                del self._finished_at[fid]
        for fid in expired:
            shutil.rmtree(self.base_dir / fid, ignore_errors=True)
            log.info("Arquivos do download %s removidos pela limpeza", fid)


class _YtdlpLogger:
    def debug(self, msg: str) -> None:
        pass

    def info(self, msg: str) -> None:
        pass

    def warning(self, msg: str) -> None:
        log.warning("yt-dlp: %s", msg)

    def error(self, msg: str) -> None:
        pass


_FRIENDLY_ERRORS = [
    ("timed out", "O YouTube demorou demais para responder. Tente de novo em instantes."),
    ("private video", "Esse vídeo é privado."),
    ("video unavailable", "Vídeo indisponível: pode ter sido removido ou bloqueado no seu país."),
    ("confirm your age", "Esse vídeo tem restrição de idade e não pode ser baixado sem login."),
    ("cookies are no longer valid", "Os cookies do YouTube expiraram. Exporte novos cookies e atualize a variável YTDLP_COOKIES."),
    ("sign in to confirm you", "O YouTube pediu verificação de que não é um robô. Tente de novo mais tarde."),
    ("members-only", "Esse vídeo é exclusivo para membros do canal."),
    ("live event will begin", "Essa transmissão ao vivo ainda não começou."),
    ("ffmpeg not found", "O ffmpeg não está instalado no servidor, então não dá para converter para MP3."),
    ("ffprobe and ffmpeg not found", "O ffmpeg não está instalado no servidor, então não dá para converter para MP3."),
    ("unable to download webpage", "Não foi possível acessar o YouTube. Verifique a conexão do servidor."),
]


def _short_error(exc: BaseException) -> str:
    lines = str(exc).replace("ERROR: ", "").strip().splitlines()
    text = lines[0] if lines else type(exc).__name__
    lowered = text.lower()
    for needle, friendly in _FRIENDLY_ERRORS:
        if needle in lowered:
            return friendly
    return text[:300]


def _cookies_text() -> str | None:
    raw = os.getenv("YTDLP_COOKIES", "").strip()
    if not raw:
        return None
    if raw.startswith("#") or "\t" in raw:
        return raw.replace("\\n", "\n").replace("\\t", "\t")
    try:
        return base64.b64decode(raw, validate=True).decode("utf-8-sig")
    except ValueError:
        log.error("YTDLP_COOKIES não está no formato cookies.txt nem em base64; seguindo sem cookies")
        return None


def has_cookies() -> bool:
    return _cookies_text() is not None


_LOGIN_COOKIES = {"LOGIN_INFO", "SID", "SAPISID", "__Secure-1PSID", "__Secure-3PSID"}


def cookies_logged_in() -> bool:
    text = _cookies_text()
    if text is None:
        return False
    now = time.time()
    for line in text.splitlines():
        if line.startswith("#HttpOnly_"):
            line = line[len("#HttpOnly_"):]
        fields = line.split("\t")
        if len(fields) < 7 or "youtube.com" not in fields[0]:
            continue
        expires = int(fields[4]) if fields[4].isdigit() else 0
        if fields[5] in _LOGIN_COOKIES and (expires == 0 or expires > now):
            return True
    return False


@contextmanager
def cookie_file() -> Iterator[str | None]:
    text = _cookies_text()
    if text is None:
        yield None
        return
    fd, path = tempfile.mkstemp(prefix="yt-cookies-", suffix=".txt")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text.rstrip("\n") + "\n")
        yield path
    finally:
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
