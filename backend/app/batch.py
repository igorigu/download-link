import io
import logging
import re
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .downloader import DownloadError, DownloadManager, FileNotAvailable
from .jobs import overall_progress
from .models import YOUTUBE_URL_RE

log = logging.getLogger(__name__)


class SpreadsheetError(Exception):
    pass


_LINK_FINDER = re.compile(
    r"(?:https?://)?(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)/[^\s,;\"'<>]+",
    re.IGNORECASE,
)


def extract_links(filename: str, content: bytes, limit: int) -> list[str]:
    suffix = Path(filename or "").suffix.lower()
    try:
        if suffix in (".xlsx", ".xlsm"):
            sheets = pd.read_excel(io.BytesIO(content), sheet_name=None, header=None, dtype=str)
            texts = [v for frame in sheets.values() for v in frame.to_numpy().ravel() if isinstance(v, str)]
        elif suffix in (".csv", ".txt"):
            texts = [content.decode("utf-8-sig", errors="replace")]
        else:
            raise SpreadsheetError("Formato não suportado. Envie um arquivo .csv ou .xlsx")
    except SpreadsheetError:
        raise
    except Exception as exc:
        raise SpreadsheetError(f"Não foi possível ler a planilha: {exc}") from exc

    links: list[str] = []
    for text in texts:
        for match in _LINK_FINDER.findall(text):
            if YOUTUBE_URL_RE.match(match) and match not in links:
                links.append(match)

    if not links:
        raise SpreadsheetError("Nenhum link do YouTube encontrado na planilha")
    if len(links) > limit:
        raise SpreadsheetError(f"A planilha tem {len(links)} links; o limite por lote é {limit}")
    return links


@dataclass
class BatchItem:
    url: str
    status: str = "PENDENTE"
    titulo: str | None = None
    filePath: str | None = None
    erro: str | None = None
    etapa: str | None = None
    progresso: float = 0.0


@dataclass
class Batch:
    id: str
    arquivo: str
    itens: list[BatchItem]
    finished_at: float | None = None
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def snapshot(self) -> dict:
        with self.lock:
            itens = [vars(i).copy() for i in self.itens]
        done = sum(i["status"] == "CONCLUIDO" for i in itens)
        failed = sum(i["status"] == "FALHOU" for i in itens)
        return {
            "id": self.id,
            "arquivo": self.arquivo,
            "status": "CONCLUIDO" if self.finished_at else "EM_ANDAMENTO",
            "total": len(itens),
            "concluidos": done,
            "falhas": failed,
            "itens": itens,
        }


class BatchManager:
    def __init__(self, downloads: DownloadManager, workers: int = 2, max_items: int = 50):
        self.downloads = downloads
        self.max_items = max_items
        self._executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="lote")
        self._batches: dict[str, Batch] = {}
        self._lock = threading.Lock()

    def create(self, filename: str, content: bytes) -> Batch:
        links = extract_links(filename, content, self.max_items)
        batch = Batch(id=uuid.uuid4().hex, arquivo=filename, itens=[BatchItem(url=u) for u in links])
        with self._lock:
            self._batches[batch.id] = batch
        threading.Thread(target=self._run, args=(batch,), name=f"lote-{batch.id[:8]}", daemon=True).start()
        log.info("Lote %s criado com %d links", batch.id, len(links))
        return batch

    def get(self, batch_id: str) -> Batch:
        with self._lock:
            batch = self._batches.get(batch_id)
        if batch is None:
            raise FileNotAvailable("Lote não encontrado")
        return batch

    def _run(self, batch: Batch) -> None:
        file_ids: list[str] = []

        def process(item: BatchItem) -> None:
            with batch.lock:
                item.status = "BAIXANDO"

            def on_progress(stage: str, percent: float | None, meta: dict) -> None:
                with batch.lock:
                    item.etapa = stage
                    item.progresso = max(item.progresso, overall_progress(stage, percent))
                    item.titulo = meta.get("title") or item.titulo

            try:
                result = self.downloads.download(item.url, batch_id=batch.id, keep=True, on_progress=on_progress)
                with batch.lock:
                    item.status, item.titulo, item.filePath = "CONCLUIDO", result.title, result.file_path
                    item.etapa, item.progresso = None, 100.0
                    file_ids.append(result.file_id)
            except DownloadError as exc:
                with batch.lock:
                    item.status, item.erro, item.etapa = "FALHOU", str(exc), None
                    item.titulo = exc.title or item.titulo
            except Exception:
                log.exception("Erro inesperado no lote %s", batch.id)
                with batch.lock:
                    item.status, item.erro = "FALHOU", "Erro inesperado"

        list(self._executor.map(process, batch.itens))
        self.downloads.release(file_ids)
        batch.finished_at = time.time()
        log.info("Lote %s concluído", batch.id)

    def build_zip(self, batch_id: str) -> Path:
        batch = self.get(batch_id)
        with batch.lock:
            paths = [i.filePath for i in batch.itens if i.status == "CONCLUIDO" and i.filePath]
        files = []
        for p in paths:
            file_id, name = p.split("/", 1)
            try:
                files.append(self.downloads.resolve_file(file_id, name))
            except FileNotAvailable:
                pass
        if not files:
            raise FileNotAvailable("Nenhum arquivo disponível neste lote")

        zip_path = self.downloads.base_dir / f"lote-{batch_id}-{uuid.uuid4().hex[:8]}.zip"
        used: set[str] = set()
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
            for f in files:
                name, n = f.name, 1
                while name in used:
                    n += 1
                    name = f"{f.stem}_{n}{f.suffix}"
                used.add(name)
                zf.write(f, arcname=name)
        return zip_path

    def cleanup(self) -> None:
        cutoff = time.time() - self.downloads.ttl_seconds
        with self._lock:
            for bid in [b.id for b in self._batches.values() if b.finished_at and b.finished_at < cutoff]:
                del self._batches[bid]
