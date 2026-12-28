"""Subidas por la API: detección, historial y aislamiento. Nunca usa Firefly."""

import httpx
import pytest
from fastapi.testclient import TestClient
from firefly_falso import FIXTURES

from ff3imp import servicio_cuentas
from ff3imp.api import crear_app
from ff3imp.config import cargar_config
from ff3imp.deteccion import figura
from ff3imp.lectores.base import FaltaPdftotext

CUENTAS = """
usuarios:
  usuario1:
    token_env: FF3_TOKEN_USUARIO1
    cuentas:
      visa:
        ff3_id: 3
        moneda: ARS
        formato: [visa_galicia_v1, visa_galicia_v2]
        tarjetas: ["1111"]
      mp: { ff3_id: 5, moneda: ARS, formato: mp_mastercard_pdf, tarjetas: ["4444"] }
  usuario2:
    token_env: FF3_TOKEN_USUARIO2
    cuentas:
      nacion: { ff3_id: 4, moneda: ARS, formato: visa_nacion, tarjetas: ["3333"] }
      nacion_vieja: { ff3_id: 6, moneda: ARS, formato: visa_nacion, tarjetas: ["9999"] }
"""


def pdf(formato, *cambios):
    texto = (FIXTURES / f"{formato}.txt").read_text("utf-8")
    for viejo, nuevo in cambios:
        assert viejo in texto
        texto = texto.replace(viejo, nuevo)
    return b"%PDF-1.4\n" + texto.encode()


@pytest.fixture
def texto_falso(monkeypatch):
    def leer(ruta):
        return ruta.read_bytes().removeprefix(b"%PDF-1.4\n").decode()

    monkeypatch.setattr("ff3imp.lectores.texto_de_pdf", leer)


@pytest.fixture
def cliente(raiz, hash_uno, hash_dos, texto_falso):
    (raiz / ".env").write_text(
        "FF3_URL=https://firefly.test\n"
        "FF3_TOKEN_USUARIO1=token-uno\nFF3_TOKEN_USUARIO2=token-dos\n"
        f"WEB_SESSION_SECRET={'s' * 32}\n"
        f"WEB_PASSWORD_USUARIO1='{hash_uno}'\nWEB_PASSWORD_USUARIO2='{hash_dos}'\n"
    )

    def sin_firefly(req):
        if req.url.path.endswith("/about/user"):  # el login lee el email del dueño del token
            return httpx.Response(503)
        raise AssertionError("las subidas no usan Firefly")

    def _cliente(usuario="usuario1", cuentas=CUENTAS):
        (raiz / "config/cuentas.yaml").write_text(cuentas)
        app = crear_app(cargar_config(raiz), transporte=httpx.MockTransport(sin_firefly))
        c = TestClient(app, raise_server_exceptions=False)
        clave = {"usuario1": "clave-uno", "usuario2": "clave-dos"}[usuario]
        r = c.post("/api/auth/login", json={"usuario": usuario, "password": clave})
        assert r.status_code == 200
        return c

    return _cliente


def subir(c, *archivos):
    r = c.post("/api/subidas", files=[("archivos", a) for a in archivos])
    assert r.status_code == 201, r.text
    return r.json()["subidas"]


def subir_uno(c, contenido, nombre="resumen.pdf"):
    (s,) = subir(c, (nombre, contenido))
    return s


def error(r):
    e = r.json()["error"]
    return r.status_code, e["codigo"]


def con_mp(**campos):
    """La configuración con otros datos en la cuenta mp, que no se reconoce por la tarjeta."""
    extra = "".join(f", {k}: {v}" for k, v in campos.items())
    return CUENTAS.replace('tarjetas: ["4444"] }', f'tarjetas: ["4444"]{extra} }}')


# Detección


@pytest.mark.parametrize(
    ("usuario", "formato", "cuenta", "desde", "hasta"),
    [
        ("usuario1", "visa_galicia_v1", "visa", None, None),
        ("usuario1", "visa_galicia_v2", "visa", "2026-11-06", "2026-12-10"),
        ("usuario2", "visa_nacion", "nacion", None, None),
    ],
)
def test_se_asigna_sola_por_la_tarjeta(cliente, usuario, formato, cuenta, desde, hasta):
    s = subir_uno(cliente(usuario), pdf(formato))
    assert (s["estado"], s["formato"], s["cuenta"]) == ("listo_para_revisar", formato, cuenta)
    assert (s["motivo_rechazo"], s["cuentas_posibles"], s["resumen"]) == (None, [], None)
    assert s["cuenta_asignada_por"] == "identificador"
    assert all(c["cierra"] and c["diferencia"] == "0.00" for c in s["control_saldo"])
    if desde:
        assert s["periodo"] == {"desde": desde, "hasta": hasta}


OTRA_MP = "      mp2: { ff3_id: 8, moneda: ARS, formato: mp_mastercard_pdf }\n  usuario2:"
DOS_MP = CUENTAS.replace("  usuario2:", OTRA_MP, 1)


def test_con_una_sola_cuenta_posible_se_asigna_por_formato(cliente):
    s = subir_uno(cliente(), pdf("mp_mastercard_pdf"), "2026-01.pdf")
    assert (s["estado"], s["cuenta"]) == ("listo_para_revisar", "mp")
    assert (s["cuenta_asignada_por"], s["cuentas_posibles"]) == ("formato", [])
    assert s["periodo"] == {"desde": "2025-12-28", "hasta": "2026-01-27"}


def test_con_dos_cuentas_posibles_se_elige(cliente):
    c = cliente(cuentas=DOS_MP)
    s = subir_uno(c, pdf("mp_mastercard_pdf"), "2026-01.pdf")
    assert (s["estado"], s["cuenta"]) == ("requiere_cuenta", None)
    assert (s["cuenta_asignada_por"], s["cuentas_posibles"]) == (None, ["mp", "mp2"])
    assert (s["periodo"], s["control_saldo"]) == (None, None)

    ruta = f"/api/subidas/{s['id']}/cuenta"
    assert error(c.post(ruta, json={"cuenta": "visa"})) == (422, "validacion")
    r = c.post(ruta, json={"cuenta": "mp"})
    assert r.status_code == 200
    assert (r.json()["estado"], r.json()["cuenta"]) == ("listo_para_revisar", "mp")
    assert r.json()["cuenta_asignada_por"] == "usuario"
    assert r.json()["cuentas_posibles"] == ["mp", "mp2"]
    assert c.get(f"/api/subidas/{s['id']}").json() == r.json()

    # todavía se puede cambiar
    r = c.post(ruta, json={"cuenta": "mp2"})
    assert (r.status_code, r.json()["cuenta"]) == (200, "mp2")
    assert error(c.post(ruta, json={"cuenta": "visa"})) == (422, "validacion")


def test_se_asigna_por_un_identificador_con_otro_formato(cliente):
    c = cliente(cuentas=con_mp(identificadores='["20000000001"]'))
    contenido = pdf("mp_mastercard_pdf", ("¡Hola, Titular!", "Titular CUIT 20-00000000-1"))
    s = subir_uno(c, contenido, "2026-01.pdf")
    assert (s["cuenta"], s["cuenta_asignada_por"]) == ("mp", "identificador")


@pytest.mark.parametrize(
    ("identificador", "texto", "esperado"),
    [
        ("20-00000000-1", "CUIT 20000000001.", True),
        ("0000123", "N° Cuenta: 0000123", True),
        ("0000123", "N° Cuenta: 90000123", False),
        ("0000123", "N° Cuenta: 00001234", False),
        ("mi.alias", "Alias: MI.ALIAS", True),
        ("", "cualquier cosa", False),
        ("--", "a--b", False),
    ],
)
def test_figura_un_identificador(identificador, texto, esperado):
    assert figura(identificador, texto) == esperado


def test_archivo_de_otro_usuario(cliente):
    s = subir_uno(cliente(), pdf("visa_nacion"))
    assert (s["estado"], s["cuenta"], s["formato"]) == ("rechazado", None, "visa_nacion")
    assert s["motivo_rechazo"] == {
        "codigo": "cuenta_de_otro_usuario",
        "mensaje": "Este archivo es de la cuenta nacion del otro usuario.",
    }
    # nada de lo que dice el archivo
    assert (s["periodo"], s["control_saldo"]) == (None, None)


def test_la_tarjeta_manda_sobre_los_identificadores(cliente):
    # el CUIT del usuario2 figura en un resumen de la tarjeta del usuario1
    ajena = """      visa_ajena:
        { ff3_id: 8, moneda: ARS, formato: visa_galicia_v2, identificadores: ["0000000000"] }
"""
    s = subir_uno(cliente(cuentas=CUENTAS + ajena), pdf("visa_galicia_v2"))
    assert (s["estado"], s["cuenta"]) == ("listo_para_revisar", "visa")


def test_coincide_con_cuentas_de_los_dos_usuarios(cliente):
    ajena = '      v: { ff3_id: 8, moneda: ARS, formato: visa_galicia_v2, tarjetas: ["2222"] }\n'
    s = subir_uno(cliente(cuentas=CUENTAS + ajena), pdf("visa_galicia_v2"))
    assert (s["estado"], s["cuentas_posibles"]) == ("requiere_cuenta", ["visa"])


def test_tarjeta_que_no_esta_configurada(cliente):
    c = cliente(cuentas=CUENTAS.replace("1111", "7777"))
    s = subir_uno(c, pdf("visa_galicia_v2"))
    assert s["motivo_rechazo"]["codigo"] == "sin_cuenta_para_formato"
    assert "tarjeta" in s["motivo_rechazo"]["mensaje"]


def test_sin_cuenta_para_el_formato(cliente):
    s = subir_uno(
        cliente("usuario2", CUENTAS.replace("mp_mastercard_pdf", "mp_csv")),
        pdf("mp_mastercard_pdf"),
        "2026-01.pdf",
    )
    assert s["motivo_rechazo"]["codigo"] == "sin_cuenta_para_formato"


def test_la_cuenta_elegida_contradice_el_archivo(cliente):
    otra = "      visa2: { ff3_id: 8, moneda: ARS, formato: visa_galicia_v2 }\n  usuario2:"
    sin_tarjeta = CUENTAS.replace('        tarjetas: ["1111"]\n', "")
    sin_tarjeta = sin_tarjeta.replace("  usuario2:", otra, 1)
    s = subir_uno(cliente(cuentas=sin_tarjeta), pdf("visa_galicia_v2"))
    assert s["estado"] == "requiere_cuenta"
    # después se corrige cuentas.yaml con otra tarjeta y se vuelve a importar
    c = cliente(cuentas=CUENTAS.replace("1111", "7777"))
    servicio_cuentas.reimportar(c.app.state.config, "usuario1")
    r = c.post(f"/api/subidas/{s['id']}/cuenta", json={"cuenta": "visa"})
    assert error(r) == (409, "cuenta_no_coincide")
    assert r.json()["error"]["detalle"] == {"cuenta": "visa"}
    assert c.get(f"/api/subidas/{s['id']}").json()["estado"] == "requiere_cuenta"


def test_saldo_que_no_cierra(cliente):
    s = subir_uno(cliente(), pdf("visa_galicia_v2", ("-84.751,48", "-84.751,47")))
    assert (s["estado"], s["cuenta"]) == ("rechazado", "visa")
    assert s["motivo_rechazo"] == {
        "codigo": "saldo_no_cierra",
        "mensaje": "El control de saldo no cierra: hay una diferencia de 0.01 ARS.",
    }
    assert [c["cierra"] for c in s["control_saldo"]] == [False, True]


@pytest.mark.parametrize(
    ("contenido", "codigo", "formato"),
    [
        (b"fecha,importe\n", "formato_desconocido", None),
        (b"", "formato_desconocido", None),
        (b"%PDF-1.4\notra cosa", "formato_desconocido", None),
        (
            b"%PDF-1.4\nEste es tu resumen de enero\nCiclo de facturaci\xc3\xb3n",
            "archivo_ilegible",
            "mp_mastercard_pdf",
        ),
    ],
)
def test_archivos_que_no_se_pueden_leer(cliente, contenido, codigo, formato):
    s = subir_uno(cliente(), contenido)
    assert (s["estado"], s["formato"]) == ("rechazado", formato)
    assert s["motivo_rechazo"]["codigo"] == codigo


def test_si_falta_pdftotext_no_se_culpa_al_archivo(cliente, monkeypatch, raiz):
    def falta(_):
        raise FaltaPdftotext("Falta instalar pdftotext.")

    c = cliente()
    monkeypatch.setattr("ff3imp.lectores.texto_de_pdf", falta)
    r = c.post("/api/subidas", files=[("archivos", ("a.pdf", b"%PDF-1.4\n"))])
    assert error(r) == (500, "interno")
    assert c.get("/api/subidas").json() == {"subidas": []}
    assert list((raiz / "data/subidas").iterdir()) == []


# Pedido


def test_varios_archivos_en_orden(cliente):
    subidas = subir(
        cliente(), ("b.pdf", pdf("visa_galicia_v2")), ("a.csv", b"x"), ("C:\\x\\c.pdf", b"")
    )
    assert [s["archivo"] for s in subidas] == ["b.pdf", "a.csv", "c.pdf"]
    assert [s["estado"] for s in subidas] == ["listo_para_revisar", "rechazado", "rechazado"]


def test_limites(cliente, monkeypatch):
    c = cliente()
    r = c.post("/api/subidas", files=[("archivos", ("a.pdf", b"x"))] * 21)
    assert error(r) == (422, "validacion")
    assert "archivos" in r.json()["error"]["detalle"]["campos"]
    assert error(c.post("/api/subidas")) == (422, "validacion")
    monkeypatch.setattr("ff3imp.api.subidas.MAXIMO_BYTES", 10)
    r = c.post(
        "/api/subidas", files=[("archivos", ("a.pdf", b"x")), ("archivos", ("b.pdf", b"x" * 11))]
    )
    assert error(r) == (413, "archivo_muy_grande")
    assert r.json()["error"]["detalle"] == {"archivo": "b.pdf"}
    assert c.get("/api/subidas").json() == {"subidas": []}


# Historial


def test_historial_y_archivo_repetido(cliente):
    c = cliente()
    primera = subir_uno(c, pdf("visa_galicia_v2"))
    otra = subir_uno(c, pdf("visa_galicia_v1"))
    repetida = subir_uno(c, pdf("visa_galicia_v2"), "copia.pdf")
    assert (primera["subida_anterior"], otra["subida_anterior"]) == (None, None)
    assert repetida["subida_anterior"] == {k: primera[k] for k in ("id", "creada", "estado")}
    assert c.get("/api/subidas").json()["subidas"] == [repetida, otra, primera]
    # si la anterior se descarta, deja de avisarse
    c.delete(f"/api/subidas/{primera['id']}")
    assert c.get(f"/api/subidas/{repetida['id']}").json()["subida_anterior"] is None


def test_el_historial_sobrevive_a_un_reinicio(cliente):
    s = subir_uno(cliente(), pdf("visa_galicia_v2"))
    assert cliente().get("/api/subidas").json()["subidas"] == [s]


def test_descartar(cliente, raiz):
    c = cliente()
    s = subir_uno(c, pdf("visa_galicia_v2"))
    assert len(list((raiz / "data/subidas").iterdir())) == 1
    r = c.delete(f"/api/subidas/{s['id']}")
    assert (r.status_code, r.content) == (204, b"")
    assert list((raiz / "data/subidas").iterdir()) == []
    assert error(c.get(f"/api/subidas/{s['id']}")) == (404, "no_encontrado")
    assert error(c.delete(f"/api/subidas/{s['id']}")) == (404, "no_encontrado")


@pytest.mark.parametrize(
    "cambios",
    [
        {"estado": "cargando"},
        {"estado": "cargado"},
        {
            "resultado": {
                "finalizado": "2026-01-01T00:00:00-03:00",
                "cargados": 1,
                "salteados": 0,
                "errores": [],
            }
        },
    ],
)
def test_no_se_descarta_lo_que_ya_cargo_algo(cliente, raiz, cambios):
    from ff3imp.subidas import Subida, Subidas

    c = cliente()
    s = subir_uno(c, pdf("visa_galicia_v2"))
    with Subidas(raiz / "data/ff3imp.sqlite").edicion("usuario1", s["id"]) as e:
        e.subida = Subida.model_validate(s | cambios)
    assert error(c.delete(f"/api/subidas/{s['id']}")) == (409, "estado_invalido")
    assert c.get(f"/api/subidas/{s['id']}").status_code == 200


def test_nadie_ve_ni_toca_las_subidas_de_otro(cliente):
    uno = cliente("usuario1")
    s = subir_uno(uno, pdf("mp_mastercard_pdf"), "2026-01.pdf")
    dos = cliente("usuario2")
    ruta = f"/api/subidas/{s['id']}"
    assert dos.get("/api/subidas").json() == {"subidas": []}
    pedidos = [
        dos.get(ruta),
        dos.delete(ruta),
        dos.post(f"{ruta}/cuenta", json={"cuenta": "mp"}),
        dos.get(f"{ruta}/plan"),
        dos.patch(f"{ruta}/movimientos/m_1", json={"excluido": True}),
        dos.post(f"{ruta}/cargar"),
        dos.get("/api/subidas/s_nada"),
    ]
    assert [error(r) for r in pedidos] == [(404, "no_encontrado")] * 7
    # ajena e inexistente responden lo mismo
    assert pedidos[0].json() == pedidos[-1].json()
    assert uno.get(ruta).json() == s
    # el mismo archivo, subido por otro, no revela la subida anterior
    assert subir_uno(dos, pdf("mp_mastercard_pdf"))["subida_anterior"] is None
