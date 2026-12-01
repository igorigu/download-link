import base64
import os

from app.downloader import cookie_file, cookies_logged_in, has_cookies

COOKIES = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tSID\tabc123\n"
SEM_LOGIN = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tPREF\thl=pt\n"
LOGIN_VENCIDO = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t1000\tLOGIN_INFO\tx\n"
HTTP_ONLY = "# Netscape HTTP Cookie File\n#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t0\t__Secure-3PSID\tx\n"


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


def test_detecta_login(monkeypatch):
    for texto, logado in [(COOKIES, True), (HTTP_ONLY, True), (SEM_LOGIN, False), (LOGIN_VENCIDO, False)]:
        monkeypatch.setenv("YTDLP_COOKIES", texto)
        assert cookies_logged_in() is logado, texto


def test_saude_informa_cookies(client, monkeypatch):
    c, _ = client
    monkeypatch.setenv("YTDLP_COOKIES", COOKIES)
    saude = c.get("/api/saude").json()
    assert saude["cookies"] is True and saude["cookiesLogin"] is True
    monkeypatch.setenv("YTDLP_COOKIES", SEM_LOGIN)
    saude = c.get("/api/saude").json()
    assert saude["cookies"] is True and saude["cookiesLogin"] is False
    monkeypatch.delenv("YTDLP_COOKIES")
    saude = c.get("/api/saude").json()
    assert saude["cookies"] is False and saude["cookiesLogin"] is False
