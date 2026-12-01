import logging
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from .downloader import DownloadError, DownloadManager, FileNotAvailable
from .models import Status

log = logging.getLogger(__name__)

_JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")


def overall_progress(stage: str, percent: float | None) -> float:
    if stage == "baixando":
        return round((percent or 0) * 0.9, 1)
    if stage == "convertendo":
        return 92.0
    return 0.0


@dataclass
class Job:
    id: str
    url: str
    status: Status = Status.STARTING
    etapa: str = "na_fila"
    progresso: float = 0.0
    titulo: str | None = None
    duracao: float | None = None
    filePath: str | None = None
    erro: str | None = None
    finished_at: float | None = None
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "id": self.id,
                "url": self.url,
                "status": self.status.value,
                "etapa": self.etapa,
                "progresso": self.progresso,
                "titulo": self.titulo,
                "duracao": self.duracao,
                "filePath": self.filePath,
                "erro": self.erro,
            }


class JobManager:
    def __init__(self, downloads: DownloadManager, workers: int = 3):
        self.downloads = downloads
        self._executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="download")
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, url: str) -> Job:
        job = Job(id=uuid.uuid4().hex, url=url)
        with self._lock:
            self._jobs[job.id] = job
        self._executor.submit(self._run, job)
        return job

    def get(self, job_id: str) -> Job:
        with self._lock:
            job = self._jobs.get(job_id) if _JOB_ID_RE.match(job_id) else None
        if job is None:
            raise FileNotAvailable("Download não encontrado")
        return job

    def _run(self, job: Job) -> None:
        def on_progress(stage: str, percent: float | None, meta: dict) -> None:
            with job.lock:
                job.status = Status.IN_PROGRESS
                job.etapa = stage
                job.progresso = max(job.progresso, overall_progress(stage, percent))
                job.titulo = meta.get("title") or job.titulo
                job.duracao = meta.get("duration") or job.duracao

        try:
            result = self.downloads.download(job.url, on_progress=on_progress)
            with job.lock:
                job.status, job.etapa, job.progresso = Status.COMPLETED, "pronto", 100.0
                job.filePath, job.titulo = result.file_path, result.title or job.titulo
        except DownloadError as exc:
            with job.lock:
                job.status, job.etapa, job.erro = Status.FAILED, "falhou", str(exc)
                job.titulo = exc.title or job.titulo
        except Exception:
            log.exception("Erro inesperado no download %s", job.id)
            with job.lock:
                job.status, job.etapa, job.erro = Status.FAILED, "falhou", "Erro inesperado"
        finally:
            job.finished_at = time.time()

    def cleanup(self) -> None:
        cutoff = time.time() - self.downloads.ttl_seconds
        with self._lock:
            for jid in [j.id for j in self._jobs.values() if j.finished_at and j.finished_at < cutoff]:
                del self._jobs[jid]
