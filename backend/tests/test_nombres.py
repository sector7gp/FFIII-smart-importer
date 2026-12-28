"""Nombre para mostrar: el elegido, el del email de Firefly o el usuario."""

import httpx
import pytest
from fastapi.testclient import TestClient

from ff3imp import auth
from ff3imp.api import crear_app
from ff3imp.config import cargar_config

EMAILS = {"token-uno": "persona@example.com", "token-otro": "otra@example.com"}


@pytest.fixture(autouse=True)
def bcrypt_rapido(monkeypatch):
    monkeypatch.setattr(auth, "_COSTO", 4)


class Firefly:
    def __init__(self):
        self.pedidos = []
        self.falla = None

    def __call__(self, req):
        assert (req.method, req.url.path) == ("GET", "/api/v1/about/user")
        self.pedidos.append(req)
        if isinstance(self.falla, Exception):
            raise self.falla
        if self.falla:
            return self.falla
        email = EMAILS[req.headers["Authorization"].removeprefix("Bearer ")]
        datos = {"id": email, "attributes": {"email": email}}
        return httpx.Response(200, json={"data": datos})


@pytest.fixture
def firefly():
    return Firefly()


@pytest.fixture
def entrar(raiz, hash_uno, firefly):
    """Arranca la app con ese token en el .env e inicia sesión."""

    def _entrar(token="token-uno"):
        (raiz / ".env").write_text(
            f"FF3_URL=https://firefly.test\nFF3_TOKEN_USUARIO1={token}\n"
            f"WEB_SESSION_SECRET={'s' * 32}\nWEB_PASSWORD_USUARIO1='{hash_uno}'\n"
        )
        app = crear_app(cargar_config(raiz), transporte=httpx.MockTransport(firefly))
        c = TestClient(app, base_url="http://localhost", raise_server_exceptions=False)
        r = login(c)
        assert r.status_code == 200
        assert r.json() == c.get("/api/me").json()
        return c

    return _entrar


def login(c, usuario="usuario1", password="clave-uno"):
    return c.post("/api/auth/login", json={"usuario": usuario, "password": password})


def visto(c):
    yo = c.get("/api/me").json()
    return yo["nombre"], yo["nombre_personalizado"]


def cambiar(c, nombre):
    return c.put("/api/me/nombre", json={"nombre": nombre})


def test_por_defecto_sale_del_email_y_se_lee_una_sola_vez(entrar, firefly):
    c = entrar()
    assert visto(c) == ("persona", False)
    login(c)
    assert visto(entrar()) == ("persona", False)
    assert len(firefly.pedidos) == 1


def test_una_password_incorrecta_no_consulta_firefly(entrar, firefly):
    firefly.falla = httpx.Response(503)
    c = entrar()
    firefly.pedidos.clear()
    assert login(c, password="otra").status_code == 401
    assert not firefly.pedidos


@pytest.mark.parametrize(
    "falla",
    [
        httpx.ReadTimeout("lento"),
        httpx.ConnectError("caído"),
        httpx.Response(503),
        httpx.Response(401),
        httpx.Response(200, json={"data": []}),
        httpx.Response(200, json={"data": {"id": "1", "attributes": {"email": None}}}),
        httpx.Response(200, text="no es json"),
    ],
)
def test_si_firefly_no_responde_se_entra_igual(entrar, firefly, falla):
    firefly.falla = falla
    c = entrar()
    assert visto(c) == ("usuario1", False)
    assert len(firefly.pedidos) == 1  # sin reintentos: el login no espera
    assert firefly.pedidos[0].extensions["timeout"]["read"] <= 5
    firefly.falla = None
    login(c)
    assert visto(c) == ("persona", False)


def test_con_otro_token_no_queda_el_email_anterior(entrar, firefly):
    entrar()
    firefly.falla = httpx.Response(503)
    c = entrar("token-otro")
    assert visto(c) == ("usuario1", False)
    firefly.falla = None
    login(c)
    assert visto(c) == ("otra", False)


def test_elegir_y_volver_al_de_por_defecto(entrar):
    c = entrar()
    r = cambiar(c, "  Persona Ejemplo ")
    assert (r.status_code, r.json()) == (200, c.get("/api/me").json())
    assert visto(c) == ("Persona Ejemplo", True)
    assert visto(entrar("token-otro")) == ("Persona Ejemplo", True)
    assert cambiar(c, None).status_code == 200
    assert visto(entrar()) == ("persona", False)


@pytest.mark.parametrize("nombre", ["x", "ñ" * 40, " " + "a" * 40 + " ", "Zoë 👩‍💻", "<b>"])
def test_nombres_validos(entrar, nombre):
    c = entrar()
    assert cambiar(c, nombre).status_code == 200
    assert visto(c) == (nombre.strip(), True)


@pytest.mark.parametrize(
    "cuerpo",
    [{"nombre": n} for n in ("", "   ", "a" * 41, "dos\nlíneas", "a\u2028b", "a\x00b", "\u200b", 5)]
    + [{}, {"nombre": "x", "usuario": "otro"}],
)
def test_nombres_invalidos(entrar, cuerpo):
    c = entrar()
    r = c.put("/api/me/nombre", json=cuerpo)
    assert (r.status_code, r.json()["error"]["codigo"]) == (422, "validacion")
    assert visto(c) == ("persona", False)


def test_email_largo(entrar, monkeypatch):
    monkeypatch.setitem(EMAILS, "token-uno", "a" * 60 + "@example.com")
    assert visto(entrar()) == ("a" * 40, False)


def test_sin_sesion(entrar):
    c = entrar()
    c.cookies.clear()
    assert cambiar(c, "x").status_code == 401


def test_usuario_de_la_web(entrar):
    """El administrador ve el nombre elegido, nunca el que sale del email."""
    admin = entrar()
    alta = admin.post("/api/usuarios", json={"usuario": "ana"}).json()
    assert alta["usuario"]["nombre"] is None
    ana = TestClient(admin.app, base_url="http://localhost")
    provisoria = alta["password_provisoria"]
    assert login(ana, "ana", provisoria).status_code == 200
    assert cambiar(ana, "Ana").status_code == 403  # antes, su propia contraseña
    nueva = {"actual": provisoria, "nueva": "una frase larga propia"}
    assert ana.put("/api/me/password", json=nueva).status_code == 204
    assert visto(ana) == ("ana", False)
    assert ana.put("/api/me/token", json={"token": "token-otro"}).status_code == 200
    assert visto(ana) == ("otra", False)

    def nombres():
        r = admin.get("/api/usuarios")
        assert "example.com" not in r.text
        return {u["usuario"]: u["nombre"] for u in r.json()["usuarios"]}

    assert nombres() == {"usuario1": None, "ana": None, "usuario2": None}
    assert cambiar(ana, "Persona").status_code == cambiar(admin, "Persona").status_code == 200
    assert nombres() == {"usuario1": "Persona", "ana": "Persona", "usuario2": None}
