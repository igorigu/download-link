import logging
import os
import threading
from contextlib import asynccontextmanager
import shutil
from datetime import date, datetime, timedelta
from enum import Enum
from http import HTTPStatus
from pathlib import Path

from fastapi import FastAPI, File, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import reports
from .batch import BatchManager, SpreadsheetError
from .downloader import DownloadError, DownloadManager, FileNotAvailable, cookies_logged_in, has_cookies
from .history import HistoryStore
from .jobs import JobManager
from .models import TIMEZONE, DownloadStatus, YoutubeLinkRequest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("DATA_DIR", PROJECT_ROOT / "backend" / "data"))

history = HistoryStore(DATA_DIR / "historico.db")
manager = DownloadManager(history, ttl_seconds=int(os.getenv("FILE_TTL_SECONDS", "600")))
batches = BatchManager(
    manager,
    workers=int(os.getenv("BATCH_WORKERS", "2")),
    max_items=int(os.getenv("BATCH_MAX_ITEMS", "50")),
)
jobs = JobManager(manager, workers=int(os.getenv("DOWNLOAD_WORKERS", "3")))


def _cleanup_loop(stop: threading.Event) -> None:
    while not stop.wait(60):
        try:
            manager.cleanup()
            batches.cleanup()
            jobs.cleanup()
        except Exception:
            log.exception("Erro na limpeza agendada")


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = threading.Event()
    threading.Thread(target=_cleanup_loop, args=(stop,), name="limpeza", daemon=True).start()
    yield
    stop.set()


app = FastAPI(
    title="YouTube Downloader",
    description="API para baixar o áudio de vídeos do YouTube em MP3",
    lifespan=lifespan,
)

cors_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:4200").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=cors_origins, allow_methods=["GET", "POST", "DELETE"], allow_headers=["*"])


def error_body(request: Request, status: HTTPStatus, message: str, errors: dict | None = None) -> JSONResponse:
    body = {
        "path": request.url.path,
        "method": request.method,
        "status": status.value,
        "statusText": status.phrase,
        "message": message,
        "timestamp": datetime.now(TIMEZONE).strftime("%d-%m-%Y %H:%M:%S"),
    }
    if errors:
        body["errors"] = errors
    return JSONResponse(status_code=status.value, content=body)


@app.exception_handler(RequestValidationError)
async def on_validation_error(request: Request, exc: RequestValidationError):
    errors = {
        str(err["loc"][-1]): str(err["msg"]).removeprefix("Value error, ")
        for err in exc.errors()
    }
    return error_body(request, HTTPStatus.BAD_REQUEST, "Validation error in fields", errors)


@app.exception_handler(DownloadError)
async def on_download_error(request: Request, exc: DownloadError):
    return error_body(request, HTTPStatus.BAD_REQUEST, str(exc))


class InvalidRequest(Exception):
    pass


@app.exception_handler(InvalidRequest)
@app.exception_handler(SpreadsheetError)
async def on_bad_request(request: Request, exc: Exception):
    return error_body(request, HTTPStatus.BAD_REQUEST, str(exc))


@app.exception_handler(FileNotAvailable)
async def on_file_not_available(request: Request, exc: FileNotAvailable):
    return error_body(request, HTTPStatus.NOT_FOUND, str(exc))


@app.post("/api/download", status_code=202, tags=["Download"])
def download_audio(request: YoutubeLinkRequest) -> dict:
    return jobs.create(request.url).snapshot()


@app.get("/api/download/{job_id}", tags=["Download"])
def get_download(job_id: str) -> dict:
    return jobs.get(job_id).snapshot()


@app.get("/api/status", response_model=DownloadStatus, tags=["Download"])
def get_status(url: str = Query(description="URL do YouTube")) -> DownloadStatus:
    return manager.get_status(url.strip())


@app.get("/api/download/{file_id}/{filename}", tags=["Download"])
def get_file(file_id: str, filename: str) -> FileResponse:
    path = manager.resolve_file(file_id, filename)
    return FileResponse(path, media_type="application/octet-stream", filename=filename)


@app.post("/api/lote", status_code=201, tags=["Lote"])
async def create_batch(arquivo: UploadFile = File(description="Planilha .csv ou .xlsx com links do YouTube")) -> dict:
    content = await arquivo.read()
    if len(content) > 5 * 1024 * 1024:
        raise SpreadsheetError("A planilha deve ter no máximo 5 MB")
    batch = batches.create(arquivo.filename or "planilha", content)
    return batch.snapshot()


@app.get("/api/lote/{batch_id}", tags=["Lote"])
def get_batch(batch_id: str) -> dict:
    return batches.get(batch_id).snapshot()


@app.get("/api/lote/{batch_id}/zip", tags=["Lote"])
def get_batch_zip(batch_id: str) -> FileResponse:
    zip_path = batches.build_zip(batch_id)
    return FileResponse(
        zip_path,
        media_type="application/zip",
        filename=f"musicas-lote-{batch_id[:8]}.zip",
        background=BackgroundTask(zip_path.unlink, missing_ok=True),
    )


class ExportFormat(str, Enum):
    json = "json"
    csv = "csv"
    xlsx = "xlsx"


XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _since(days: int) -> datetime | None:
    if days <= 0:
        return None
    today = datetime.now(TIMEZONE).date()
    return datetime.combine(today - timedelta(days=days - 1), datetime.min.time())


def _attachment(content: bytes, media_type: str, filename: str) -> Response:
    return Response(content, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/historico", tags=["Histórico e relatórios"])
def get_history(
    formato: ExportFormat = ExportFormat.json,
    dias: int = Query(0, ge=0, description="Últimos N dias (0 = tudo)"),
):
    df = history.dataframe(_since(dias))
    table = reports.history_table(df)
    stamp = datetime.now(TIMEZONE).strftime("%Y-%m-%d")
    if formato is ExportFormat.csv:
        return _attachment(reports.to_csv(table), "text/csv; charset=utf-8", f"historico-{stamp}.csv")
    if formato is ExportFormat.xlsx:
        return _attachment(reports.to_excel({"Histórico": table}), XLSX_MEDIA, f"historico-{stamp}.xlsx")
    return JSONResponse(table.astype(object).where(table.notna(), None).to_dict(orient="records"))


@app.get("/api/relatorio", tags=["Histórico e relatórios"])
def get_report(
    dias: int = Query(30, ge=0, description="Últimos N dias (0 = tudo)"),
    formato: ExportFormat = ExportFormat.json,
):
    df = history.dataframe(_since(dias))
    report = reports.build_report(df, dias or None, datetime.now(TIMEZONE).date())
    if formato is ExportFormat.json:
        return report
    stamp = datetime.now(TIMEZONE).strftime("%Y-%m-%d")
    if formato is ExportFormat.csv:
        per_day = reports.report_sheets(report, df)["Por dia"]
        return _attachment(reports.to_csv(per_day), "text/csv; charset=utf-8", f"relatorio-{stamp}.csv")
    content = reports.to_excel(reports.report_sheets(report, df))
    return _attachment(content, XLSX_MEDIA, f"relatorio-{stamp}.xlsx")


def _cleanup_range(de: date | None, ate: date | None, tudo: bool) -> tuple[date | None, date | None]:
    if de is None and ate is None and not tudo:
        raise InvalidRequest("Informe 'de', 'ate' ou tudo=true")
    if de and ate and de > ate:
        raise InvalidRequest("'de' deve ser antes de 'ate'")
    return de, ate


@app.get("/api/historico/contagem", tags=["Histórico e relatórios"])
def count_history(de: date | None = None, ate: date | None = None, tudo: bool = False) -> dict:
    start, end = _cleanup_range(de, ate, tudo)
    return {"registros": history.count(start, end)}


@app.delete("/api/historico", tags=["Histórico e relatórios"])
def delete_history(de: date | None = None, ate: date | None = None, tudo: bool = False) -> dict:
    start, end = _cleanup_range(de, ate, tudo)
    removed = history.delete(start, end)
    log.info("Histórico: %d registros apagados (de=%s, ate=%s)", removed, start, end)
    return {"apagados": removed}


@app.get("/api/saude", tags=["Sistema"])
def health() -> dict:
    from yt_dlp.version import __version__ as ytdlp_version

    ffmpeg = os.getenv("FFMPEG_LOCATION") or shutil.which("ffmpeg")
    return {"status": "ok", "ytDlp": ytdlp_version, "ffmpeg": bool(ffmpeg), "cookies": has_cookies(), "cookiesLogin": cookies_logged_in()}


class SPAStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404 and not path.startswith("api"):
                return await super().get_response("index.html", scope)
            raise


frontend_dist = Path(os.getenv("FRONTEND_DIST", PROJECT_ROOT / "frontend/dist/youtoube-downloader/browser"))
if frontend_dist.is_dir():
    app.mount("/", SPAStaticFiles(directory=frontend_dist, html=True), name="frontend")
