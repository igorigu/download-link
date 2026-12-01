import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.batch import BatchManager
from app.downloader import DownloadManager
from app.history import HistoryStore
from app.jobs import JobManager

URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def fake_ytdlp(title="Minha Musica", duration=212, video_id=None):
    def run(url: str, target: Path, meta: dict, report) -> None:
        meta.update(title=title, duration=duration, video_id=video_id or url[-11:])
        for pct in (0.0, 50.0, 100.0):
            report("baixando", pct)
        report("convertendo", None)
        (target / f"{title.replace(' ', '_')}.mp3").write_bytes(b"ID3" + b"x" * 300_000)
    return run


def wait_job(c: TestClient, job_id: str, timeout: float = 10) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = c.get(f"/api/download/{job_id}").json()
        if body["status"] in ("COMPLETED", "FAILED"):
            return body
        time.sleep(0.02)
    raise AssertionError("download não terminou")


def start_and_wait(c: TestClient, url: str = URL) -> dict:
    r = c.post("/api/download", json={"url": url})
    assert r.status_code == 202, r.text
    return wait_job(c, r.json()["id"])


@pytest.fixture
def app_state(tmp_path, monkeypatch):
    history = HistoryStore(tmp_path / "historico.db")
    manager = DownloadManager(history, base_dir=tmp_path / "downloads", ttl_seconds=0)
    batches = BatchManager(manager, workers=2, max_items=5)
    jobs = JobManager(manager, workers=3)
    monkeypatch.setattr(main, "history", history)
    monkeypatch.setattr(main, "manager", manager)
    monkeypatch.setattr(main, "batches", batches)
    monkeypatch.setattr(main, "jobs", jobs)
    return history, manager, batches


@pytest.fixture
def client(app_state):
    with TestClient(main.app) as c:
        yield c, app_state[1]
