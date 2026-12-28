import json
import re
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from ff3imp.api import crear_app
from ff3imp.api.catalogos import Categorias, Cuentas
from ff3imp.api.cuentas import CuentaEditada, CuentaNueva
from ff3imp.api.sesion import (
    COOKIE,
    CambioNombre,
    CambioPassword,
    DatosLogin,
    TokenGuardado,
    TokenNuevo,
)
from ff3imp.api.subidas import (
    Correccion,
    CuentaElegida,
    ListaSubidas,
    MovimientoCorregido,
    PlanSubida,
)
from ff3imp.api.usuarios import Acceso, ConPasswordProvisoria, ListaUsuarios, UsuarioNuevo
from ff3imp.config import ErrorConfig, cargar_config
from ff3imp.servicio_cuentas import Configuracion, CuentaConfigurada
from ff3imp.servicio_usuarios import Perfil
from ff3imp.subidas import Subida

CONTRATO = (Path(__file__).resolve().parents[2] / "docs/api.md").read_text("utf-8")
CUENTAS_FF3 = {
    "token-uno": [("7", "Caja de uno"), ("8", "Ajena a la configuración")],
    "token-dos": [("20", "Caja de dos")],
}


def firefly(req: httpx.Request) -> httpx.Response:
    """Cada token ve solo lo suyo, como en Firefly."""
    if req.url.path.endswith("/about/user"):
        datos = {"id": "1", "attributes": {"email": "persona@example.com"}}
        return httpx.Response(200, json={"data": datos})
    token = req.headers["Authorization"].removeprefix("Bearer ")
    if req.url.path.endswith("/accounts"):
        base = {"type": "asset", "currency_code": "ARS", "active": True}
        filas = [{"id": i, "attributes": base | {"name": n}} for i, n in CUENTAS_FF3[token]]
    else:
        nombres = ["servicios", "Banco", f"Solo de {token}"]
        filas = [{"id": n, "attributes": {"name": n}} for n in nombres]
    return httpx.Response(200, json={"data": filas, "meta": {"pagination": {"total_pages": 1}}})


@pytest.fixture
def config(raiz, hash_uno, hash_dos):
    cuentas = raiz / "config/cuentas.yaml"
    cuentas.write_text(
        cuentas.read_text()
        + "    cuentas:\n      caja_dos: { ff3_id: 20, moneda: ARS, formato: mp_csv }\n"
    )
    (raiz / ".env").write_text(
        "FF3_URL=https://firefly.test\n"
        "FF3_TOKEN_USUARIO1=token-uno\nFF3_TOKEN_USUARIO2=token-dos\n"
        f"WEB_SESSION_SECRET={'s' * 32}\n"
        f"WEB_PASSWORD_USUARIO1='{hash_uno}'\nWEB_PASSWORD_USUARIO2='{hash_dos}'\n"
    )
    return cargar_config(raiz)


@pytest.fixture
def cliente(config):
    def _cliente(usuario=None, transporte=firefly, base="http://localhost"):
        app = crear_app(config, transporte=httpx.MockTransport(transporte))
        c = TestClient(app, base_url=base, raise_server_exceptions=False)
        if usuario:
            r = entrar(c, usuario)
            assert r.status_code == 200, r.text
        return c

    return _cliente


def entrar(c, usuario, password=None):
    password = password or {"usuario1": "clave-uno", "usuario2": "clave-dos"}[usuario]
    return c.post("/api/auth/login", json={"usuario": usuario, "password": password})


def error(r):
    cuerpo = r.json()
    assert cuerpo.keys() == {"error"}
    assert cuerpo["error"].keys() == {"codigo", "mensaje", "detalle"}
    return r.status_code, cuerpo["error"]["codigo"]


# Sesión


def test_login_me_logout(cliente):
    c = cliente()
    assert error(c.get("/api/me")) == (401, "no_autenticado")
    r = entrar(c, "usuario1")
    perfil = {
        "usuario": "usuario1",
        "nombre": "persona",
        "nombre_personalizado": False,
        "admin": True,
        "gestion": "servidor",
        "debe_cambiar_password": False,
        "tiene_token": True,
    }
    assert (r.status_code, r.json()) == (200, perfil)
    assert c.get("/api/me").json() == perfil
    r = c.post("/api/auth/logout")
    assert (r.status_code, r.content) == (204, b"")
    assert error(c.get("/api/me")) == (401, "no_autenticado")


@pytest.mark.parametrize(("base", "segura"), [("http://localhost", False), ("https://x", True)])
def test_atributos_de_la_cookie(cliente, base, segura):
    cookie = entrar(cliente(base=base), "usuario1").headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    assert {"HttpOnly", "SameSite=strict", "Max-Age=43200"} <= set(cookie.split("; "))
    assert ("Secure" in cookie.split("; ")) == segura


def test_credenciales_invalidas_no_aclara_que_fallo(cliente):
    c = cliente()
    mala, nadie = entrar(c, "usuario1", "mal"), entrar(c, "nadie", "mal")
    assert error(mala) == (401, "credenciales_invalidas")
    assert mala.json() == nadie.json()
    assert "set-cookie" not in mala.headers


def test_demasiados_intentos(cliente):
    c = cliente()
    for _ in range(5):
        entrar(c, "usuario1", "mal")
    r = entrar(c, "usuario1")
    assert error(r) == (429, "demasiados_intentos")
    assert r.json()["error"]["detalle"]["reintentar_en"] > 0


def test_validacion_no_repite_la_password(cliente):
    r = cliente().post("/api/auth/login", json={"password": ["secreta"]})
    assert error(r) == (422, "validacion")
    assert r.json()["error"]["detalle"]["campos"] == {
        "usuario": "Falta este campo.",
        "password": "El valor no es válido.",
    }
    assert "secreta" not in r.text


# Aislamiento entre usuarios


def test_cada_usuario_ve_solo_sus_cuentas_y_categorias(cliente):
    uno, dos = cliente("usuario1"), cliente("usuario2")
    assert [(c["clave"], c["nombre"]) for c in uno.get("/api/cuentas").json()["cuentas"]] == [
        ("caja", "Caja de uno"),
        ("visa", "visa"),  # sin ff3_id todavía
        ("fima", "fima"),
    ]
    assert dos.get("/api/cuentas").json()["cuentas"] == [
        {"clave": "caja_dos", "nombre": "Caja de dos", "moneda": "ARS", "formatos": ["mp_csv"]}
    ]
    nombres = [c["nombre"] for c in uno.get("/api/categorias").json()["categorias"]]
    assert nombres == ["Banco", "servicios", "Solo de token-uno"]
    assert "Solo de token-dos" in dos.get("/api/categorias").text


def test_el_usuario_sale_solo_de_la_cookie(cliente):
    c = cliente("usuario1")
    r = c.get("/api/cuentas?usuario=usuario2&user=usuario2", headers={"X-User": "usuario2"})
    assert "caja_dos" not in r.text


def test_una_cookie_alterada_no_sirve(cliente):
    c = cliente("usuario1")
    _, resto = c.cookies[COOKIE].split(".", 1)
    c.cookies.clear()
    c.cookies.set(COOKIE, f"InVzdWFyaW8yIg.{resto}")  # "usuario2" con la firma de usuario1
    assert error(c.get("/api/me")) == (401, "no_autenticado")


def test_todo_menos_el_login_exige_sesion(cliente):
    c = cliente()
    rutas = c.app.openapi()["paths"]
    for ruta, metodos in rutas.items():
        for metodo in metodos:
            if ruta != "/api/auth/login":
                assert error(c.request(metodo, ruta)) == (401, "no_autenticado"), ruta


# Errores


def test_firefly_caido(cliente):
    r = cliente("usuario1", lambda _: httpx.Response(401)).get("/api/categorias")
    assert error(r) == (502, "firefly_error")
    assert "token-uno" not in r.text


def test_error_inesperado_no_muestra_detalles(cliente):
    def romper(req):
        if req.url.path.endswith("/about/user"):
            return firefly(req)
        raise RuntimeError("detalle interno")

    r = cliente("usuario1", romper).get("/api/categorias")
    assert error(r) == (500, "interno")
    assert "detalle interno" not in r.text


def test_ruta_inexistente(cliente):
    assert error(cliente().get("/api/nada")) == (404, "no_encontrado")


@pytest.mark.parametrize("secreto", ["", "corto"])
def test_no_arranca_sin_un_secreto_seguro(raiz, secreto):
    with (raiz / ".env").open("a") as env:
        env.write(f"WEB_SESSION_SECRET={secreto}\n")
    with pytest.raises(ErrorConfig, match="WEB_SESSION_SECRET"):
        crear_app(cargar_config(raiz))


# Contrato


def seccion(metodo, ruta):
    m = re.search(
        rf"^### `{metodo} {re.escape(ruta)}`\n(.*?)(?=^#{{2,3}} |\Z)", CONTRATO, re.M | re.S
    )
    assert m, f"{metodo} {ruta} no está en docs/api.md"
    return m[1]


def test_el_openapi_coincide_con_el_contrato(cliente):
    en_contrato = set(re.findall(r"^\| (\w+) \| \[`([^`]+)`\]", CONTRATO, re.M))
    openapi = cliente().app.openapi()
    en_api = {(m.upper(), r) for r, metodos in openapi["paths"].items() for m in metodos}
    assert en_api == en_contrato
    assert f"— v{openapi['info']['version']}\n" in CONTRATO


@pytest.mark.parametrize(
    ("metodo", "ruta", "modelos"),
    [
        ("POST", "/api/auth/login", [DatosLogin, Perfil]),
        ("GET", "/api/me", [Perfil]),
        ("PUT", "/api/me/nombre", [CambioNombre, Perfil]),
        ("PUT", "/api/me/password", [CambioPassword]),
        ("PUT", "/api/me/token", [TokenNuevo, TokenGuardado]),
        ("GET", "/api/usuarios", [ListaUsuarios]),
        ("POST", "/api/usuarios", [UsuarioNuevo, ConPasswordProvisoria]),
        ("PATCH", "/api/usuarios/{usuario}", [Acceso]),
        ("GET", "/api/cuentas", [Cuentas]),
        ("GET", "/api/configuracion/cuentas", [Configuracion]),
        ("POST", "/api/configuracion/cuentas", [CuentaNueva, CuentaConfigurada]),
        ("PUT", "/api/configuracion/cuentas/{clave}", [CuentaEditada]),
        ("GET", "/api/categorias", [Categorias]),
        ("POST", "/api/subidas", [ListaSubidas]),
        ("GET", "/api/subidas", [ListaSubidas]),
        ("GET", "/api/subidas/{id}", [Subida]),
        ("POST", "/api/subidas/{id}/cuenta", [CuentaElegida, Subida]),
        ("GET", "/api/subidas/{id}/plan", [PlanSubida]),
        ("PATCH", "/api/subidas/{id}/movimientos/{mid}", [Correccion, MovimientoCorregido]),
        ("POST", "/api/subidas/{id}/cargar", [Subida]),
    ],
)
def test_los_ejemplos_del_contrato_son_validos(metodo, ruta, modelos):
    ejemplos = map(json.loads, re.findall(r"```json\n(.*?)```", seccion(metodo, ruta), re.S))
    for modelo, ejemplo in zip(modelos, ejemplos, strict=False):
        leido = modelo.model_validate(ejemplo)
        # En una corrección, un campo que no se manda es distinto de uno en null.
        solo_enviados = modelo is Correccion
        assert leido.model_dump(mode="json", exclude_unset=solo_enviados) == ejemplo


def test_el_openapi_declara_los_errores_con_su_forma(cliente):
    openapi = cliente().app.openapi()
    for ruta in openapi["paths"].values():
        for operacion in ruta.values():
            for estado, respuesta in operacion["responses"].items():
                if int(estado) >= 400:
                    esquema = respuesta["content"]["application/json"]["schema"]
                    assert esquema["$ref"].endswith("/RespuestaError")
