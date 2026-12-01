import base64
import os

from app.downloader import cookie_file, has_cookies

COOKIES = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tSID\tabc123\n"


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def test_sem_cookies(monkeypatch):
    monkeypatch.delenv("YTDLP_COOKIES", raising=False)
    assert not has_cookies()
    with cookie_file() as path:
        assert path is None


def test_cookies_em_texto(monkeypatch):
    monkeypatch.setenv("YTDLP_COOKIES", COOKIES)
    with cookie_file() as path:
        assert _read(path) == COOKIES
    assert not os.path.exists(path)


def test_cookies_em_texto_numa_linha_so(monkeypatch):
    monkeypatch.setenv("YTDLP_COOKIES", COOKIES.replace("\n", "\\n").replace("\t", "\\t"))
    with cookie_file() as path:
        assert _read(path) == COOKIES


def test_cookies_em_base64(monkeypatch):
    monkeypatch.setenv("YTDLP_COOKIES", base64.b64encode(COOKIES.encode()).decode())
    assert has_cookies()
    with cookie_file() as path:
        assert _read(path) == COOKIES
    assert not os.path.exists(path)


def test_cookies_invalidos_sao_ignorados(monkeypatch):
    monkeypatch.setenv("YTDLP_COOKIES", "isso não é um cookie")
    assert not has_cookies()
    with cookie_file() as path:
        assert path is None


def test_saude_informa_cookies(client, monkeypatch):
    c, _ = client
    monkeypatch.setenv("YTDLP_COOKIES", COOKIES)
    assert c.get("/api/saude").json()["cookies"] is True
    monkeypatch.delenv("YTDLP_COOKIES")
    assert c.get("/api/saude").json()["cookies"] is False
