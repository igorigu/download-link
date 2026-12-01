import io
from datetime import datetime, timedelta

import pandas as pd

from app.downloader import DownloadError
from app.history import DownloadRecord
from app.models import TIMEZONE
from conftest import URL, fake_ytdlp, start_and_wait


def _today():
    return datetime.now(TIMEZONE).replace(tzinfo=None, microsecond=0)


def test_every_download_is_recorded(client, app_state, monkeypatch):
    c, manager = client
    monkeypatch.setattr(manager, "_run_ytdlp", fake_ytdlp(title="Boa Musica", duration=185))
    start_and_wait(c)

    def boom(url, target, meta, report):
        meta["title"] = "Musica Ruim"
        raise DownloadError("ERROR: Postprocessing: ffmpeg not found")

    monkeypatch.setattr(manager, "_run_ytdlp", boom)
    start_and_wait(c)

    rows = c.get("/api/historico").json()
    assert [r["Resultado"] for r in rows] == ["Falha", "Sucesso"]
    falha, sucesso = rows
    assert sucesso["Título"] == "Boa Musica"
    assert sucesso["Duração"] == "3:05"
    assert sucesso["Tamanho (MB)"] > 0
    assert sucesso["Link"] == URL
    assert falha["Título"] == "Musica Ruim"
    assert "ffmpeg não está instalado" in falha["Erro"]


def test_history_exports_csv_and_excel(client, monkeypatch):
    c, manager = client
    monkeypatch.setattr(manager, "_run_ytdlp", fake_ytdlp(title="Canção Ação"))
    start_and_wait(c)

    csv = c.get("/api/historico", params={"formato": "csv"})
    assert csv.status_code == 200
    assert "attachment" in csv.headers["content-disposition"]
    text = csv.content.decode("utf-8-sig")
    assert text.splitlines()[0].startswith("Data;Link;Título;Duração")
    assert "Canção Ação" in text

    xlsx = c.get("/api/historico", params={"formato": "xlsx"})
    df = pd.read_excel(io.BytesIO(xlsx.content))
    assert df.loc[0, "Título"] == "Canção Ação"
    assert df.loc[0, "Resultado"] == "Sucesso"


def test_report_numbers(client, app_state):
    history = app_state[0]
    now = _today()

    def add(days_ago, video_id, title, status, elapsed):
        t = now - timedelta(days=days_ago)
        history.add(DownloadRecord(
            started_at=t, finished_at=t, url=f"https://youtu.be/{video_id}", video_id=video_id,
            title=title, status=status, elapsed_seconds=elapsed, duration_seconds=200,
            size_bytes=5 * 1_048_576 if status == "COMPLETED" else None,
        ))

    add(0, "aaa", "Musica A", "COMPLETED", 10)
    add(0, "aaa", "Musica A", "COMPLETED", 20)
    add(1, "aaa", "Musica A", "COMPLETED", 30)
    add(1, "bbb", "Musica B", "COMPLETED", 40)
    add(2, "ccc", "Musica C", "FAILED", 5)
    add(40, "zzz", "Antiga", "COMPLETED", 99)

    c, _ = client
    r = c.get("/api/relatorio", params={"dias": 7}).json()
    assert r["total"] == 5
    assert r["sucessos"] == 4
    assert r["falhas"] == 1
    assert r["taxaFalha"] == 20.0
    assert r["tempoMedioConversao"] == 25.0
    assert r["tamanhoTotalMb"] == 20.0
    assert r["maisBaixadas"][0] == {"titulo": "Musica A", "link": "https://youtu.be/aaa", "downloads": 3}
    assert len(r["porDia"]) == 7
    assert r["porDia"][-1] == {"data": now.date().isoformat(), "total": 2, "sucessos": 2, "falhas": 0}
    assert r["porDia"][-3]["falhas"] == 1

    tudo = c.get("/api/relatorio", params={"dias": 0}).json()
    assert tudo["total"] == 6

    xlsx = c.get("/api/relatorio", params={"dias": 7, "formato": "xlsx"})
    sheets = pd.read_excel(io.BytesIO(xlsx.content), sheet_name=None)
    assert list(sheets) == ["Resumo", "Mais baixadas", "Por dia", "Histórico"]
    assert sheets["Mais baixadas"].loc[0, "Downloads"] == 3


def test_empty_report(client):
    c, _ = client
    r = c.get("/api/relatorio").json()
    assert r["total"] == 0
    assert r["taxaFalha"] == 0.0
    assert r["tempoMedioConversao"] is None
    assert r["maisBaixadas"] == []
    assert len(r["porDia"]) == 30
    assert c.get("/api/relatorio", params={"formato": "xlsx"}).status_code == 200
    assert c.get("/api/historico", params={"formato": "csv"}).status_code == 200


def test_history_cleanup_by_range_and_all(client, app_state):
    history = app_state[0]
    now = _today()
    for days_ago in (0, 1, 10, 40, 100):
        t = now - timedelta(days=days_ago)
        history.add(DownloadRecord(started_at=t, finished_at=t, url=URL, status="COMPLETED", elapsed_seconds=1))

    c, _ = client
    cutoff = (now - timedelta(days=30)).date().isoformat()
    assert c.get("/api/historico/contagem", params={"ate": cutoff}).json() == {"registros": 2}
    assert c.delete("/api/historico", params={"ate": cutoff}).json() == {"apagados": 2}
    assert len(c.get("/api/historico").json()) == 3

    one_day = (now - timedelta(days=1)).date().isoformat()
    assert c.delete("/api/historico", params={"de": one_day, "ate": one_day}).json() == {"apagados": 1}

    assert c.delete("/api/historico").status_code == 400
    assert c.get("/api/historico/contagem", params={"de": "2026-12-10", "ate": "2026-12-01"}).status_code == 400

    assert c.delete("/api/historico", params={"tudo": "true"}).json() == {"apagados": 2}
    assert c.get("/api/historico").json() == []
