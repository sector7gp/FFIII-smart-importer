"""Cuentas configuradas por la web: importación, validación, uso y aislamiento."""

import logging

import httpx
import pytest
from fastapi.testclient import TestClient
from firefly_falso import FIXTURES
from typer.testing import CliRunner

from ff3imp import servicio_usuarios
from ff3imp.api import crear_app
from ff3imp.cli import app as cli
from ff3imp.config import cargar_config
from ff3imp.lectores import LECTORES_CSV, LECTORES_PDF, LECTORES_XLSX
from ff3imp.servicio_cuentas import FORMATOS, _clave

YAML = """
usuarios:
  usuario1:
    token_env: FF3_TOKEN_USUARIO1
    cuentas:
      caja:
        ff3_id: 1
        moneda: ARS
        formato: galicia_xlsx
        transferencias: [{ match: "^PAGO VISA", cuenta: visa }]
      visa:
        ff3_id: 3
        moneda: ARS
        formato: [visa_galicia_v1, visa_galicia_v2]
        tarjetas: ["1111"]
        pagos_desde: { ARS: caja }
  usuario2:
    token_env: FF3_TOKEN_USUARIO2
"""
FIREFLY = {
    "token-uno": [
        ("1", "Caja", "ARS", True),
        ("3", "Visa", "ARS", True),
        ("4", "Mercado Pago", "ARS", True),
        ("5", "Dólares", "USD", True),
        ("6", "Vieja", "ARS", False),
        ("7", "Euros", "EUR", True),
    ],
    "token-dos": [("20", "Caja de dos", "ARS", True)],
}
VACIA = {
    "formatos": [],
    "tarjetas": [],
    "identificadores": [],
    "pagos_desde": {},
    "transferencias": [],
}
RUTA = "/api/configuracion/cuentas"


def firefly(req):
    assert req.method == "GET"
    if req.url.path.endswith("/about/user"):
        datos = {"id": "1", "attributes": {"email": "persona@example.com"}}
        return httpx.Response(200, json={"data": datos})
    token = req.headers["Authorization"].removeprefix("Bearer ")
    filas = [
        {"id": i, "attributes": {"name": n, "type": "asset", "currency_code": m, "active": a}}
        for i, n, m, a in FIREFLY[token]
    ]
    return httpx.Response(200, json={"data": filas, "meta": {"pagination": {"total_pages": 1}}})


@pytest.fixture
def crear(raiz, hash_uno, hash_dos, monkeypatch):
    monkeypatch.setattr(
        "ff3imp.lectores.texto_de_pdf",
        lambda _: (FIXTURES / "visa_galicia_v2.txt").read_text(),
    )
    (raiz / ".env").write_text(
        "FF3_URL=https://firefly.test\nFF3_TOKEN_USUARIO1=token-uno\nFF3_TOKEN_USUARIO2=token-dos\n"
        f"WEB_SESSION_SECRET={'s' * 32}\n"
        f"WEB_PASSWORD_USUARIO1='{hash_uno}'\nWEB_PASSWORD_USUARIO2='{hash_dos}'\n"
    )

    def _crear(yaml=YAML, transporte=firefly):
        (raiz / "config/cuentas.yaml").write_text(yaml)
        return crear_app(cargar_config(raiz), transporte=httpx.MockTransport(transporte))

    return _crear


@pytest.fixture
def cliente(crear):
    def _cliente(usuario="usuario1", app=None):
        c = TestClient(app or crear(), raise_server_exceptions=False)
        clave = {"usuario1": "clave-uno", "usuario2": "clave-dos"}[usuario]
        r = c.post("/api/auth/login", json={"usuario": usuario, "password": clave})
        assert r.status_code == 200
        return c

    return _cliente


@pytest.fixture
def c(cliente):
    return cliente()


def error(r):
    return r.status_code, r.json()["error"]["codigo"]


def campos(r):
    assert error(r) == (422, "validacion")
    return set(r.json()["error"]["detalle"]["campos"])


def configuradas(c):
    return {x["clave"]: x for x in c.get(RUTA).json()["configuradas"]}


def subir(c):
    r = c.post("/api/subidas", files=[("archivos", ("resumen.pdf", b"%PDF-"))])
    return r.json()["subidas"][0]


# Importación


def test_importa_cuentas_yaml(c):
    r = c.get(RUTA).json()
    assert r["configuradas"] == [
        VACIA
        | {
            "clave": "caja",
            "ff3_id": "1",
            "nombre": "Caja",
            "moneda": "ARS",
            "formatos": ["galicia_xlsx"],
            "transferencias": [{"match": "^PAGO VISA", "cuenta": "visa"}],
        },
        VACIA
        | {
            "clave": "visa",
            "ff3_id": "3",
            "nombre": "Visa",
            "moneda": "ARS",
            "formatos": ["visa_galicia_v1", "visa_galicia_v2"],
            "tarjetas": ["1111"],
            "pagos_desde": {"ARS": "caja"},
        },
    ]
    # ni las configuradas, ni las inactivas, ni las de otra moneda
    assert r["disponibles"] == [
        {"ff3_id": "4", "nombre": "Mercado Pago", "moneda": "ARS"},
        {"ff3_id": "5", "nombre": "Dólares", "moneda": "USD"},
    ]


def test_despues_de_importar_manda_la_web(c, crear, cliente, caplog):
    assert c.put(f"{RUTA}/visa", json=VACIA | {"tarjetas": ["2222"]}).status_code == 200
    # reiniciar sin tocar el archivo no avisa ni pisa nada
    with caplog.at_level(logging.WARNING):
        otra = cliente(app=crear())
    assert not caplog.records
    assert configuradas(otra)["visa"]["tarjetas"] == ["2222"]
    # editarlo tampoco pisa nada, pero avisa
    with caplog.at_level(logging.WARNING):
        otra = cliente(app=crear(YAML.replace("1111", "3333")))
    assert "importar-cuentas --user usuario1" in caplog.text
    assert "3333" not in caplog.text
    assert configuradas(otra)["visa"]["tarjetas"] == ["2222"]


def test_un_usuario_sin_cuentas_en_el_yaml_las_puede_completar_despues(cliente, crear):
    assert configuradas(cliente("usuario2")) == {}
    dos = "    cuentas:\n      caja_dos: { ff3_id: 20, moneda: ARS, formato: bna_csv }\n"
    assert set(configuradas(cliente("usuario2", crear(YAML + dos)))) == {"caja_dos"}


def test_reimportar_por_linea_de_comandos(c, crear, cliente, raiz, monkeypatch):
    c.put(f"{RUTA}/visa", json=VACIA)
    monkeypatch.chdir(raiz)
    comando = ["importar-cuentas", "--user", "usuario1"]
    assert CliRunner().invoke(cli, comando, input="n\n").exit_code == 1
    assert configuradas(c)["visa"]["tarjetas"] == []
    r = CliRunner().invoke(cli, [*comando, "--yes"])
    assert r.exit_code == 0 and "2 cuentas" in r.output
    assert configuradas(c)["visa"]["tarjetas"] == ["1111"]


def test_reimportar_no_deja_subidas_sin_cuenta(c, crear, raiz, monkeypatch):
    assert subir(c)["cuenta"] == "visa"
    crear(YAML.replace("cuenta: visa", "cuenta: tarjeta").replace("      visa:", "      tarjeta:"))
    monkeypatch.chdir(raiz)
    r = CliRunner().invoke(cli, ["importar-cuentas", "--user", "usuario1", "--yes"])
    assert r.exit_code == 1 and "visa" in r.output
    assert set(configuradas(c)) == {"caja", "visa"}


def test_reimportar_sin_cuentas_en_el_yaml(c, raiz, monkeypatch):
    monkeypatch.chdir(raiz)
    r = CliRunner().invoke(cli, ["importar-cuentas", "--user", "usuario2", "--yes"])
    assert r.exit_code == 1


# Agregar, cambiar y quitar


def test_agregar_una_cuenta(c):
    datos = {"ff3_id": "4", "formatos": ["mp_csv", "mp_csv"], "identificadores": [" alias.mp "]}
    r = c.post(RUTA, json=datos)
    assert (r.status_code, r.json()) == (
        201,
        VACIA
        | {
            "clave": "mercado_pago",
            "ff3_id": "4",
            "nombre": "Mercado Pago",
            "moneda": "ARS",
            "formatos": ["mp_csv"],
            "identificadores": ["alias.mp"],
        },
    )
    assert configuradas(c)["mercado_pago"] == r.json()
    assert "mercado_pago" in {x["clave"] for x in c.get("/api/cuentas").json()["cuentas"]}
    assert [d["ff3_id"] for d in c.get(RUTA).json()["disponibles"]] == ["5"]


@pytest.mark.parametrize("ff3_id", ["1", "6", "7", "20", "99"])
def test_solo_se_agregan_las_disponibles(c, ff3_id):
    assert campos(c.post(RUTA, json={"ff3_id": ff3_id})) == {"ff3_id"}
    assert set(configuradas(c)) == {"caja", "visa"}


def test_una_tarjeta_nueva_sirve_desde_la_proxima_subida(c):
    datos = {k: v for k, v in configuradas(c)["visa"].items() if k in VACIA}
    assert c.put(f"{RUTA}/visa", json=datos | {"tarjetas": ["7777"]}).status_code == 200
    s = subir(c)
    assert s["motivo_rechazo"]["codigo"] == "sin_cuenta_para_formato"
    c.put(f"{RUTA}/visa", json=datos | {"tarjetas": ["7777", "1111"]})
    assert subir(c)["cuenta"] == "visa"


@pytest.mark.parametrize(
    ("cambio", "campo"),
    [
        ({"formatos": ["otro"]}, "formatos"),
        ({"tarjetas": ["123"]}, "tarjetas"),
        ({"tarjetas": ["12a4"]}, "tarjetas"),
        ({"tarjetas": ["١٢٣٤"]}, "tarjetas"),
        ({"identificadores": ["1-2"]}, "identificadores"),
        ({"pagos_desde": {"ARS": "visa"}}, "pagos_desde"),
        ({"pagos_desde": {"ARS": "nada"}}, "pagos_desde"),
        ({"pagos_desde": {"USD": "caja"}}, "pagos_desde"),
        ({"transferencias": [{"match": "^X", "cuenta": "visa"}]}, "transferencias"),
        ({"transferencias": [{"match": "^X", "cuenta": "nada"}]}, "transferencias"),
        ({"transferencias": [{"match": "(", "cuenta": "caja"}]}, "transferencias"),
        ({"transferencias": [{"match": "", "cuenta": "caja"}]}, "transferencias.0.match"),
        ({"transferencias": [{"match": "x" * 201, "cuenta": "caja"}]}, "transferencias.0.match"),
        ({"ff3_id": "4"}, "ff3_id"),
        ({"moneda": "USD"}, "moneda"),
    ],
)
def test_datos_invalidos(c, cambio, campo):
    antes = configuradas(c)
    assert campos(c.put(f"{RUTA}/visa", json=VACIA | cambio)) == {campo}
    assert configuradas(c) == antes


def test_put_exige_todos_los_campos(c):
    assert campos(c.put(f"{RUTA}/visa", json={"tarjetas": []})) == set(VACIA) - {"tarjetas"}


def test_quitar(c):
    assert error(c.delete(f"{RUTA}/caja")) == (409, "cuenta_en_uso")  # la nombra la visa
    c.put(f"{RUTA}/visa", json=VACIA)
    r = c.delete(f"{RUTA}/caja")
    assert (r.status_code, r.content) == (204, b"")
    assert set(configuradas(c)) == {"visa"}
    assert error(c.delete(f"{RUTA}/caja")) == (404, "no_encontrado")
    assert error(c.put(f"{RUTA}/caja", json=VACIA)) == (404, "no_encontrado")


def test_no_se_quita_una_cuenta_con_subidas(c):
    s = subir(c)
    c.put(f"{RUTA}/caja", json=VACIA)  # que nadie más nombre a la visa
    assert error(c.delete(f"{RUTA}/visa")) == (409, "cuenta_en_uso")
    assert c.delete(f"/api/subidas/{s['id']}").status_code == 204
    assert c.delete(f"{RUTA}/visa").status_code == 204


def test_no_se_quita_la_otra_cuenta_de_un_movimiento(c, crear, cliente):
    def con_movimientos(req):
        if req.url.path.endswith("/accounts"):
            return firefly(req)
        return httpx.Response(200, json={"data": [], "meta": {"pagination": {"total_pages": 1}}})

    c = cliente(app=crear(transporte=con_movimientos))
    visa = {k: v for k, v in configuradas(c)["visa"].items() if k in VACIA}
    dolares = c.post(RUTA, json={"ff3_id": "5"}).json()["clave"]
    c.put(f"{RUTA}/visa", json=visa | {"pagos_desde": {"ARS": "caja", "USD": dolares}})
    plan = c.get(f"/api/subidas/{subir(c)['id']}/plan").json()
    usadas = {m["contraparte"] for m in plan["movimientos"]} - {None}
    assert usadas
    c.put(f"{RUTA}/visa", json=visa | {"pagos_desde": {}})
    c.put(f"{RUTA}/caja", json=VACIA)
    for clave in usadas:
        assert error(c.delete(f"{RUTA}/{clave}")) == (409, "cuenta_en_uso")


# Aislamiento y usuarios de la web


def test_cada_usuario_configura_solo_las_suyas(cliente, crear):
    app = crear()
    uno, dos = cliente("usuario1", app), cliente("usuario2", app)
    assert configuradas(dos) == {}
    assert error(dos.put(f"{RUTA}/caja", json=VACIA)) == (404, "no_encontrado")
    assert error(dos.delete(f"{RUTA}/caja")) == (404, "no_encontrado")
    assert campos(dos.post(RUTA, json={"ff3_id": "4"})) == {"ff3_id"}
    assert dos.post(RUTA, json={"ff3_id": "20"}).json()["clave"] == "caja_de_dos"
    assert set(configuradas(uno)) == {"caja", "visa"}


def test_un_usuario_de_la_web_empieza_sin_cuentas(crear, c):
    config = c.app.state.config
    servicio_usuarios.crear(config, "ana")
    assert servicio_usuarios.vigente(config).usuarios["ana"].cuentas == {}


def test_sin_token(crear, cliente, raiz):
    env = raiz / ".env"
    env.write_text(env.read_text().replace("token-uno", ""))
    c = cliente(app=crear())
    for r in (c.get(RUTA), c.post(RUTA, json={"ff3_id": "4"}), c.put(f"{RUTA}/visa", json=VACIA)):
        assert error(r) == (409, "falta_token")


def test_firefly_caido(crear, cliente):
    c = cliente(app=crear(transporte=lambda _: httpx.Response(404)))
    assert error(c.get(RUTA)) == (502, "firefly_error")


# Detalles


def test_estan_todos_los_formatos():
    lectores = (*LECTORES_PDF, *LECTORES_XLSX, *LECTORES_CSV)
    assert {f.formato for f in FORMATOS} == {x.formato for x in lectores}


@pytest.mark.parametrize(
    ("nombre", "existentes", "clave"),
    [
        ("Caja de ahorro Nación (u$s)", (), "caja_de_ahorro_nacion_u_s"),
        ("Visa", ("visa", "visa_2"), "visa_3"),
        ("💳", (), "cuenta"),
        ("a" * 60, (), "a" * 40),
    ],
)
def test_clave(nombre, existentes, clave):
    assert _clave(nombre, existentes) == clave
