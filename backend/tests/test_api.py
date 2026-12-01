import threading

from app.downloader import DownloadError
from app.jobs import overall_progress
from conftest import URL, fake_ytdlp, start_and_wait, wait_job


def test_download_runs_in_background_with_progress(client, monkeypatch):
    c, manager = client
    reached = threading.Event()
    release = threading.Event()

    def run(url, target, meta, report):
        meta["title"] = "Minha Musica"
        report("baixando", 40.0)
        reached.set()
        release.wait(5)
        fake_ytdlp()(url, target, meta, report)

    monkeypatch.setattr(manager, "_run_ytdlp", run)

    r = c.post("/api/download", json={"url": URL})
    assert r.status_code == 202
    job_id = r.json()["id"]

    assert reached.wait(5)
    middle = c.get(f"/api/download/{job_id}").json()
    assert middle["status"] == "IN_PROGRESS"
    assert middle["etapa"] == "baixando"
    assert middle["progresso"] == 36.0
    assert middle["titulo"] == "Minha Musica"
    assert middle["filePath"] is None

    release.set()
    done = wait_job(c, job_id)
    assert done["status"] == "COMPLETED"
    assert done["progresso"] == 100.0
    assert done["filePath"].endswith("/Minha_Musica.mp3")

    f = c.get(f"/api/download/{done['filePath']}")
    assert f.status_code == 200
    assert f.content.startswith(b"ID3")
    assert 'filename="Minha_Musica.mp3"' in f.headers["content-disposition"]
    assert c.get("/api/status", params={"url": URL}).json()["status"] == "COMPLETED"


def test_overall_progress_mapping():
    assert overall_progress("baixando", 0) == 0
    assert overall_progress("baixando", 100) == 90
    assert overall_progress("baixando", None) == 0
    assert overall_progress("convertendo", None) == 92


def test_invalid_url_returns_400(client):
    c, _ = client
    r = c.post("/api/download", json={"url": "https://vimeo.com/123"})
    assert r.status_code == 400
    assert "Invalid YouTube URL" in r.json()["errors"]["url"]


def test_unknown_job_is_404(client):
    c, _ = client
    assert c.get("/api/download/" + "f" * 32).status_code == 404
    assert c.get("/api/download/nao-existe").status_code == 404


def test_failed_download_reports_error_and_title(client, monkeypatch):
    c, manager = client

    def boom(url, target, meta, report):
        meta["title"] = "Musica que falha"
        raise DownloadError("ERROR: [youtube] xyz: Video unavailable")

    monkeypatch.setattr(manager, "_run_ytdlp", boom)
    body = start_and_wait(c)
    assert body["status"] == "FAILED"
    assert body["etapa"] == "falhou"
    assert body["erro"] == "Vídeo indisponível: pode ter sido removido ou bloqueado no seu país."
    assert body["titulo"] == "Musica que falha"
    assert c.get("/api/status", params={"url": URL}).json()["status"] == "FAILED"
    assert list(manager.base_dir.iterdir()) == []


def test_concurrent_downloads_get_their_own_files(client, monkeypatch):
    c, manager = client
    barrier = threading.Barrier(2)

    def run(url, target, meta, report):
        barrier.wait(timeout=5)
        (target / f"{url[-1]}.mp3").write_bytes(url.encode())

    monkeypatch.setattr(manager, "_run_ytdlp", run)
    urls = [URL[:-1] + "A", URL[:-1] + "B"]
    ids = [c.post("/api/download", json={"url": u}).json()["id"] for u in urls]
    paths = [wait_job(c, i)["filePath"] for i in ids]

    for u, path in zip(urls, paths):
        assert c.get(f"/api/download/{path}").content == u.encode()


def test_path_traversal_is_blocked(client):
    c, _ = client
    assert c.get("/api/download/" + "0" * 32 + "/..%2F..%2Fsecret.txt").status_code == 404
    assert c.get("/api/download/not-an-id/x.mp3").status_code == 404


def test_cleanup_removes_finished_downloads(client, monkeypatch):
    c, manager = client
    monkeypatch.setattr(manager, "_run_ytdlp", fake_ytdlp())
    path = start_and_wait(c)["filePath"]
    manager.cleanup()
    assert c.get(f"/api/download/{path}").status_code == 404


def test_health(client):
    c, _ = client
    body = c.get("/api/saude").json()
    assert body["status"] == "ok"
    assert body["ytDlp"]
    assert isinstance(body["ffmpeg"], bool)


def test_unknown_errors_keep_original_text():
    from app.downloader import _short_error
    assert _short_error(Exception("ERROR: algo estranho\nlinha 2")) == "algo estranho"
    assert _short_error(Exception("ERROR: Read timed out. (read timeout=20.0)")).startswith("O YouTube demorou")
