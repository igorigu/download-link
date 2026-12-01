import io
import time
import zipfile

import pandas as pd

from app.downloader import DownloadError
from conftest import fake_ytdlp

LINKS = [
    "https://www.youtube.com/watch?v=aaaaaaaaaaa",
    "https://youtu.be/bbbbbbbbbbb",
    "https://www.youtube.com/watch?v=ccccccccccc",
]


def _wait(c, batch_id, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = c.get(f"/api/lote/{batch_id}").json()
        if body["status"] == "CONCLUIDO":
            return body
        time.sleep(0.05)
    raise AssertionError("lote não terminou")


def _xlsx(rows) -> bytes:
    buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(buf, index=False)
    return buf.getvalue()


def test_batch_from_excel_downloads_all_and_zips(client, monkeypatch):
    c, manager = client
    titles = {LINKS[0]: "Um", LINKS[1]: "Dois", LINKS[2]: "Um"}

    def run(url, target, meta, report):
        fake_ytdlp(title=titles[url])(url, target, meta, report)

    monkeypatch.setattr(manager, "_run_ytdlp", run)
    planilha = _xlsx({"Nome": ["x", "y", "z", "w"], "Link do vídeo": LINKS + [LINKS[0]]})

    r = c.post("/api/lote", files={"arquivo": ("musicas.xlsx", planilha)})
    assert r.status_code == 201
    created = r.json()
    assert created["total"] == 3

    body = _wait(c, created["id"])
    assert body["concluidos"] == 3 and body["falhas"] == 0
    assert all(i["filePath"] for i in body["itens"])
    assert all(i["progresso"] == 100.0 and i["etapa"] is None for i in body["itens"])

    z = c.get(f"/api/lote/{created['id']}/zip")
    assert z.status_code == 200
    names = sorted(zipfile.ZipFile(io.BytesIO(z.content)).namelist())
    assert names == ["Dois.mp3", "Um.mp3", "Um_2.mp3"]

    rows = c.get("/api/historico").json()
    assert len(rows) == 3
    assert {r["Lote"] for r in rows} == {created["id"]}


def test_batch_from_csv_without_header_and_with_failures(client, monkeypatch):
    c, manager = client

    def run(url, target, meta, report):
        if "bbb" in url:
            meta["title"] = "Video B"
            raise DownloadError("ERROR: [youtube] bbbbbbbbbbb: Video unavailable")
        fake_ytdlp()(url, target, meta, report)

    monkeypatch.setattr(manager, "_run_ytdlp", run)
    csv = "\n".join(LINKS + ["isso não é link", ""]).encode()
    created = c.post("/api/lote", files={"arquivo": ("links.csv", csv)}).json()
    body = _wait(c, created["id"])
    assert body["concluidos"] == 2
    assert body["falhas"] == 1
    failed = [i for i in body["itens"] if i["status"] == "FALHOU"]
    assert failed[0]["url"] == LINKS[1]
    assert failed[0]["titulo"] == "Video B"
    assert failed[0]["erro"].startswith("Vídeo indisponível")


def test_batch_rejects_bad_spreadsheets(client):
    c, _ = client
    r = c.post("/api/lote", files={"arquivo": ("vazio.csv", b"nome\nfulano\n")})
    assert r.status_code == 400
    assert "Nenhum link" in r.json()["message"]

    r = c.post("/api/lote", files={"arquivo": ("doc.pdf", b"%PDF")})
    assert r.status_code == 400

    many = "\n".join(f"https://youtu.be/{i:011d}" for i in range(6)).encode()
    r = c.post("/api/lote", files={"arquivo": ("muitos.csv", many)})
    assert r.status_code == 400
    assert "limite" in r.json()["message"]

    assert c.get("/api/lote/naoexiste").status_code == 404
