"""Usuarios creados por la web: alta, primer ingreso, permisos y token de Firefly."""

import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from typer.testing import CliRunner

from ff3imp import auth, servicio_usuarios
from ff3imp.api import crear_app
from ff3imp.cli import app as cli
from ff3imp.config import ErrorConfig, FaltaToken, cargar_config
from ff3imp.usuarios import Cifrador, UsuariosWeb

CLAVE = "una frase larga propia"
# token → id y email de su dueño en Firefly
DUENOS = {
    "token-uno": ("1", "uno@example.com"),
    "token-uno-bis": ("1", "uno@example.com"),
    "token-ana": ("5", "ana@example.com"),
    "token-ana-bis": ("5", "ana@example.com"),
    "token-beto": ("6", "beto@example.com"),
}


@pytest.fixture(autouse=True)
def bcrypt_rapido(monkeypatch):
    monkeypatch.setattr(auth, "_COSTO", 4)


@pytest.fixture
def pedidos():
    return []


@pytest.fixture
def firefly(pedidos):
    def responder(req: httpx.Request) -> httpx.Response:
        pedidos.append(req)
        token = req.headers["Authorization"].removeprefix("Bearer ")
        if token not in DUENOS:
            return httpx.Response(401, json={"message": "Unauthenticated."})
        id_, email = DUENOS[token]
        if req.url.path.endswith("/about/user"):
            return httpx.Response(200, json={"data": {"id": id_, "attributes": {"email": email}}})
        filas = [{"id": "1", "attributes": {"name": f"Categoría de {email}"}}]
        meta = {"pagination": {"total_pages": 1}}
        return httpx.Response(200, json={"data": filas, "meta": meta})

    return httpx.MockTransport(responder)


@pytest.fixture
def configurar(raiz, hash_uno, hash_dos):
    def _configurar(secreto="s" * 32, extra=""):
        (raiz / ".env").write_text(
            "FF3_URL=https://firefly.test\nFF3_TOKEN_USUARIO1=token-uno\n"
            f"WEB_SESSION_SECRET={secreto}\n"
            f"WEB_PASSWORD_USUARIO1='{hash_uno}'\nWEB_PASSWORD_USUARIO2='{hash_dos}'\n{extra}"
        )
        return cargar_config(raiz)

    return _configurar


@pytest.fixture
def app(configurar, firefly):
    return crear_app(configurar(), transporte=firefly)


@pytest.fixture
def cliente(app):
    def _cliente(usuario, password, de=None):
        c = TestClient(de or app, base_url="http://localhost", raise_server_exceptions=False)
        assert entrar(c, usuario, password).status_code == 200
        return c

    return _cliente


@pytest.fixture
def admin(cliente):
    return cliente("usuario1", "clave-uno")


@pytest.fixture
def alta(admin, cliente):
    """Un usuario que ya eligió su contraseña y, si se pide, cargó su token."""

    def _alta(nombre="ana", token=None):
        provisoria = admin.post("/api/usuarios", json={"usuario": nombre}).json()
        c = cliente(nombre, provisoria["password_provisoria"])
        assert cambiar(c, provisoria["password_provisoria"], CLAVE).status_code == 204
        if token:
            assert c.put("/api/me/token", json={"token": token}).status_code == 200
        return c

    return _alta


def entrar(c, usuario, password):
    return c.post("/api/auth/login", json={"usuario": usuario, "password": password})


def cambiar(c, actual, nueva):
    return c.put("/api/me/password", json={"actual": actual, "nueva": nueva})


def error(r):
    return r.status_code, r.json()["error"]["codigo"]


def campos(r):
    assert error(r) == (422, "validacion")
    return set(r.json()["error"]["detalle"]["campos"])


# Alta y primer ingreso


def test_alta_y_primer_ingreso_completo(admin, cliente):
    r = admin.post("/api/usuarios", json={"usuario": "ana"})
    assert r.status_code == 201
    assert r.headers["cache-control"] == "no-store"
    provisoria = r.json()["password_provisoria"]
    assert len(provisoria) == 19

    ana = cliente("ana", provisoria)
    perfil = ana.get("/api/me").json()
    assert perfil == {
        "usuario": "ana",
        "nombre": "ana",
        "nombre_personalizado": False,
        "admin": False,
        "gestion": "web",
        "debe_cambiar_password": True,
        "tiene_token": False,
    }
    assert cambiar(ana, provisoria, CLAVE).status_code == 204
    # sigue adentro, con una cookie nueva
    assert not ana.get("/api/me").json()["debe_cambiar_password"]
    assert error(ana.get("/api/categorias")) == (409, "falta_token")

    r = ana.put("/api/me/token", json={"token": " token-ana\n"})
    assert (r.status_code, r.json()) == (200, {"usuario_firefly": "ana@example.com"})
    assert ana.get("/api/me").json()["tiene_token"]
    assert "ana@example.com" in ana.get("/api/categorias").text
    assert ana.get("/api/subidas").json() == {"subidas": []}


def test_con_la_provisoria_solo_se_puede_cambiarla(admin, cliente, app):
    provisoria = admin.post("/api/usuarios", json={"usuario": "ana"}).json()["password_provisoria"]
    ana = cliente("ana", provisoria)
    libres = {"/api/auth/login", "/api/auth/logout", "/api/me", "/api/me/password"}
    for ruta, metodos in app.openapi()["paths"].items():
        for metodo in metodos:
            if ruta not in libres:
                assert error(ana.request(metodo, ruta)) == (403, "cambiar_password"), ruta
    assert ana.post("/api/auth/logout").status_code == 204


@pytest.mark.parametrize("nombre", ["", "an", "a" * 31, "Ana", "ana maría", "../ana", "ana\n"])
def test_nombres_invalidos(admin, nombre):
    assert campos(admin.post("/api/usuarios", json={"usuario": nombre})) == {"usuario"}


def test_nombres_repetidos(admin):
    assert admin.post("/api/usuarios", json={"usuario": "ana"}).status_code == 201
    for nombre in ("ana", "usuario2"):  # de la web y del servidor
        r = admin.post("/api/usuarios", json={"usuario": nombre})
        assert error(r) == (409, "usuario_existente")


# Permisos


def test_solo_el_administrador_administra(alta, cliente, app):
    for c in (alta(), cliente("usuario2", "clave-dos")):
        for ruta, metodos in app.openapi()["paths"].items():
            if ruta.startswith("/api/usuarios"):
                for metodo in metodos:
                    r = c.request(metodo, ruta.replace("{usuario}", "ana"))
                    assert error(r) == (403, "no_autorizado"), ruta


def test_listado_sin_secretos(admin, alta):
    alta("beto", "token-beto")
    alta("ana")
    r = admin.get("/api/usuarios")
    usuarios = r.json()["usuarios"]
    assert [(u["usuario"], u["admin"], u["gestion"], u["tiene_token"]) for u in usuarios] == [
        ("usuario1", True, "servidor", True),
        ("ana", False, "web", False),
        ("beto", False, "web", True),
        ("usuario2", False, "servidor", False),
    ]
    assert [u["creado"] is None for u in usuarios] == [True, False, False, True]
    assert not any(x in r.text for x in ("token-", "$2b$", "example.com"))


def test_web_admin(configurar, firefly, cliente):
    app = crear_app(configurar(extra="WEB_ADMIN=usuario2\n"), transporte=firefly)
    assert cliente("usuario2", "clave-dos", app).get("/api/usuarios").status_code == 200
    r = cliente("usuario1", "clave-uno", app).get("/api/usuarios")
    assert error(r) == (403, "no_autorizado")


def test_web_admin_desconocido(configurar):
    with pytest.raises(ErrorConfig, match="WEB_ADMIN"):
        configurar(extra="WEB_ADMIN=nadie\n")


def test_los_del_servidor_no_se_cambian_por_la_web(admin):
    definido = (409, "definido_en_servidor")
    assert error(admin.patch("/api/usuarios/usuario1", json={"activo": False})) == definido
    assert error(admin.post("/api/usuarios/usuario2/password")) == definido
    assert error(cambiar(admin, "clave-uno", CLAVE)) == definido
    assert error(admin.put("/api/me/token", json={"token": "token-ana"})) == definido
    assert admin.get("/api/me").status_code == 200


def test_usuario_inexistente(admin):
    assert error(admin.patch("/api/usuarios/nadie", json={"activo": True})) == (
        404,
        "no_encontrado",
    )
    assert error(admin.post("/api/usuarios/nadie/password")) == (404, "no_encontrado")


# Desactivar y resetear


def test_desactivar_cierra_las_sesiones_y_reactivar_no_las_revive(admin, alta, cliente):
    ana = alta(token="token-ana")
    r = admin.patch("/api/usuarios/ana", json={"activo": False})
    assert (r.status_code, r.json()["activo"]) == (200, False)
    assert error(ana.get("/api/me")) == (401, "no_autenticado")
    assert error(entrar(ana, "ana", CLAVE)) == (401, "credenciales_invalidas")
    assert admin.patch("/api/usuarios/ana", json={"activo": True}).json()["activo"]
    assert error(ana.get("/api/me")) == (401, "no_autenticado")
    assert cliente("ana", CLAVE).get("/api/me").json()["tiene_token"]


@pytest.mark.parametrize("cuerpo", [{}, {"activo": "no"}, {"activo": None}, {"admin": True}])
def test_patch_invalido(admin, alta, cuerpo):
    alta()
    assert error(admin.patch("/api/usuarios/ana", json=cuerpo)) == (422, "validacion")


def test_resetear_la_password(admin, alta, cliente):
    ana = alta(token="token-ana")
    r = admin.post("/api/usuarios/ana/password")
    assert r.status_code == 200 and r.json()["usuario"]["debe_cambiar_password"]
    assert error(ana.get("/api/me")) == (401, "no_autenticado")
    assert error(entrar(ana, "ana", CLAVE)) == (401, "credenciales_invalidas")
    perfil = cliente("ana", r.json()["password_provisoria"]).get("/api/me").json()
    assert perfil["debe_cambiar_password"] and perfil["tiene_token"]


# Contraseña


def test_cambiar_la_password_cierra_las_demas_sesiones(alta, cliente):
    una, otra = alta(), cliente("ana", CLAVE)
    assert cambiar(una, CLAVE, "otra frase bien larga").status_code == 204
    assert una.get("/api/me").status_code == 200
    assert error(otra.get("/api/me")) == (401, "no_autenticado")


@pytest.mark.parametrize(
    ("actual", "nueva", "campo"),
    [
        (CLAVE, "corta", "nueva"),
        (CLAVE, "ñ" * 40, "nueva"),
        (CLAVE, CLAVE, "nueva"),
        ("equivocada", "otra frase bien larga", "actual"),
    ],
)
def test_cambios_de_password_invalidos(alta, cliente, actual, nueva, campo):
    ana = alta()
    r = cambiar(ana, actual, nueva)
    assert campos(r) == {campo}
    assert "frase" not in r.text
    cliente("ana", CLAVE)  # no cambió


def test_no_se_puede_adivinar_la_password_con_una_sesion(alta):
    ana = alta()
    for _ in range(5):
        cambiar(ana, "equivocada", "otra frase bien larga")
    assert error(cambiar(ana, CLAVE, "otra frase bien larga")) == (429, "demasiados_intentos")


# Token de Firefly


@pytest.mark.parametrize("token", ["", "   ", "vencido", "con espacio", "ñandú", "a\r\nX-Otro: 1"])
def test_token_invalido(alta, token):
    ana = alta()
    r = ana.put("/api/me/token", json={"token": token})
    assert campos(r) == {"token"}
    assert not token.strip() or token.strip() not in r.text
    assert not ana.get("/api/me").json()["tiene_token"]


@pytest.mark.parametrize("token", ["token-uno-bis", "token-beto"])
def test_token_de_otro_usuario(alta, token):
    alta("beto", "token-beto")
    ana = alta()
    r = ana.put("/api/me/token", json={"token": token})
    assert error(r) == (409, "token_de_otro_usuario")
    assert "example.com" not in r.text
    assert not ana.get("/api/me").json()["tiene_token"]


def test_renovar_el_propio_token(alta):
    ana = alta(token="token-ana")
    assert ana.put("/api/me/token", json={"token": "token-ana-bis"}).status_code == 200


def test_con_cuentas_no_se_puede_pasar_a_otro_firefly(alta, app, monkeypatch):
    ana = alta(token="token-ana")
    vigente = servicio_usuarios.vigente

    def con_cuentas(config):
        c = vigente(config)
        cuentas = c.usuarios["usuario1"].cuentas
        ana = c.usuarios["ana"].model_copy(update={"cuentas": cuentas})
        return c.model_copy(update={"usuarios": c.usuarios | {"ana": ana}})

    monkeypatch.setattr(servicio_usuarios, "vigente", con_cuentas)
    r = ana.put("/api/me/token", json={"token": "token-beto"})
    assert error(r) == (409, "token_de_otro_usuario")
    assert ana.put("/api/me/token", json={"token": "token-ana-bis"}).status_code == 200


def test_firefly_caido_no_guarda_el_token(alta, configurar, cliente):
    alta()
    caido = crear_app(configurar(), transporte=httpx.MockTransport(lambda _: httpx.Response(404)))
    ana = cliente("ana", CLAVE, caido)
    r = ana.put("/api/me/token", json={"token": "token-ana"})
    assert error(r) == (502, "firefly_error")
    assert not ana.get("/api/me").json()["tiene_token"]


def test_comprobar_el_token_solo_lee(alta, pedidos):
    alta(token="token-ana")
    assert pedidos and {p.method for p in pedidos} == {"GET"}


def test_en_la_base_no_queda_nada_en_claro(alta, raiz):
    alta(token="token-ana")
    base = (raiz / "data/ff3imp.sqlite").read_bytes()
    assert b"token-ana" not in base and CLAVE.encode() not in base


def test_otro_secreto_obliga_a_cargar_el_token_de_nuevo(alta, configurar, firefly, cliente):
    alta(token="token-ana")
    ana = cliente("ana", CLAVE, crear_app(configurar(secreto="x" * 32), transporte=firefly))
    assert not ana.get("/api/me").json()["tiene_token"]
    assert ana.put("/api/me/token", json={"token": "token-ana"}).status_code == 200


def test_un_token_copiado_a_otro_usuario_no_se_lee(alta, raiz, cliente):
    alta(token="token-ana")
    beto = alta("beto")
    with sqlite3.connect(raiz / "data/ff3imp.sqlite") as con:
        con.execute(
            "UPDATE usuarios_web SET token_cifrado ="
            " (SELECT token_cifrado FROM usuarios_web WHERE usuario = 'ana')"
        )
    assert not beto.get("/api/me").json()["tiene_token"]


def test_cifrador():
    c = Cifrador(SecretStr("s" * 32))
    uno, dos = (c.cifrar("ana", SecretStr("secreto")) for _ in range(2))
    assert uno != dos
    assert c.descifrar("ana", uno).get_secret_value() == "secreto"
    assert c.descifrar("beto", uno) is None


# Configuración y línea de comandos


def test_si_el_nombre_pasa_al_servidor_manda_el_servidor(alta, raiz, configurar):
    alta(token="token-ana")
    cuentas = raiz / "config/cuentas.yaml"
    cuentas.write_text(cuentas.read_text() + "  ana:\n    token_env: FF3_TOKEN_ANA\n")
    config = configurar()
    c = servicio_usuarios.vigente(config)
    assert "ana" not in c.web and servicio_usuarios.credencial(config, "ana") is None
    with pytest.raises(FaltaToken, match="FF3_TOKEN_ANA"):
        c.token("ana")


def test_la_cli_conoce_a_los_usuarios_de_la_web(alta, raiz, monkeypatch):
    alta()
    monkeypatch.chdir(raiz)
    r = CliRunner().invoke(cli, ["accounts", "--user", "ana"])
    assert r.exit_code == 1 and "cargalo en la web" in r.output


def test_leer_usuarios_no_crea_la_base(raiz):
    assert UsuariosWeb(raiz / "data/ff3imp.sqlite").todos() == []
    assert not (raiz / "data").exists()
