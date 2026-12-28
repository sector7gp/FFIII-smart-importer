import re
from datetime import date

import httpx
import pytest
import yaml
from typer.testing import CliRunner

from ff3imp import servicio
from ff3imp.bootstrap import a_yaml, comercio, proponer
from ff3imp.cli import app
from ff3imp.config import Regla, cargar_config
from ff3imp.ff3 import Categorizada


def historial(*filas):
    return [Categorizada(descripcion=d, categoria=c) for d, c in filas]


def reglas(propuestas):
    return [(p.regla.match, p.regla.categoria, p.aciertos, p.total) for p in propuestas]


@pytest.mark.parametrize(
    ("descripcion", "esperado"),
    [
        ("DISCO SM 977", "DISCO SM"),
        ("184DEXTER SG CABILDO             02/09", "DEXTER SG CABILDO"),
        ("184-DEXTER SG CAB Y", "DEXTER SG CAB Y"),
        ("273027*MOVISTAR AREN Cuota 02/06", "MOVISTAR AREN"),
        ("MERPAGO*AUSOL", "MERPAGO*AUSOL"),
        ("Spotify P48FB606 Spotify P", "SPOTIFY SPOTIFY P"),
        ("SERVICIO WEB P1pEa5Ls USD          6,77", "SERVICIO WEB"),
        ("IIBB PERCEP-CABA 2,00%(   12290,70)", "IIBB PERCEP-CABA"),
        ("AFIP VEP 1701744146 27947", "AFIP VEP"),
        ("123456", ""),
    ],
)
def test_comercio(descripcion, esperado):
    assert comercio(descripcion) == esperado


def test_agrupa_sucursales_y_cuotas_del_mismo_comercio():
    p = proponer(
        historial(
            ("DISCO SM 977", "Alimentos"),
            ("DISCO  SM 12", "Alimentos"),
            ("TIENDA*UNO 01/03", "Hogar"),
            ("TIENDA*UNO 02/03", "Hogar"),
        ),
        [],
    )
    assert reglas(p.reglas) == [
        (r"^TIENDA\*UNO", "Hogar", 2, 2),
        ("^DISCO SM", "Alimentos", 2, 2),
    ]
    assert (p.movimientos, p.cubiertos) == (4, 4)


def test_cada_regla_alcanza_a_las_descripciones_de_su_comercio():
    descripciones = ["184DEXTER SG", "DEXTER 99 SG", "77-DEXTER SG"]
    (p,) = proponer(historial(*((d, "Ropa") for d in descripciones)), []).reglas
    assert all(p.regla.coincide(d) for d in descripciones)
    assert re.compile(p.regla.match)


def test_usa_comodin_solo_donde_hay_un_codigo_en_el_medio():
    filas = [("PAGO DE LUZ 1234 CASA CENTRAL", "Hogar"), ("PAGO DE LUZ 99 CASA CENTRAL", "Hogar")]
    (p,) = proponer(historial(*filas), []).reglas
    assert p.regla.match == "^PAGO DE LUZ.*CASA CENTRAL"


def test_no_propone_lo_que_ya_cubren_las_reglas_actuales():
    actuales = [Regla(match="^OSDE", categoria="Salud")]
    p = proponer(historial(("OSDE 1", "Salud"), ("OSDE 2", "Salud")), actuales)
    assert (p.reglas, p.ya_cubiertos, p.cubiertos) == ([], 2, 2)


def test_un_comercio_con_varias_categorias_queda_como_dudoso():
    filas = [("KIOSCO", "Alimentos")] * 3 + [("KIOSCO", "Salud")] * 2
    p = proponer(historial(*filas), [])
    assert p.reglas == []
    assert reglas(p.dudosas) == [("^KIOSCO", "Alimentos", 3, 5)]


def test_una_regla_se_mide_por_todo_lo_que_alcanza():
    # "^CASA" también alcanzaría a CASAMIENTO, de otra categoría
    filas = [("CASA", "Hogar")] * 2 + [("CASAMIENTO", "Regalos")]
    assert reglas(proponer(historial(*filas), []).dudosas) == [("^CASA", "Hogar", 2, 3)]


def test_la_regla_mas_especifica_va_primero():
    filas = [("CASA", "Hogar")] * 2 + [("CASAMIENTO", "Regalos")] * 2
    p = proponer(historial(*filas), [])
    assert [r.regla.match for r in p.reglas] == ["^CASAMIENTO", "^CASA"]


def test_minimo_de_movimientos():
    una = historial(("COMERCIO", "Hogar"))
    assert proponer(una, []).reglas == []
    assert len(proponer(una, [], minimo=1).reglas) == 1


def test_el_yaml_sirve_como_reglas(raiz):
    filas = [("L'ARTE*UNO", "Ocio/Arte: varios")] * 2 + [("KIOSCO", "A"), ("KIOSCO", "B")]
    texto = a_yaml(proponer(historial(*filas), []), "usuario1")
    assert "# 2 de 2" in texto
    assert "#  - match: '^KIOSCO'" in texto
    assert len(yaml.safe_load(texto)["usuario1"]) == 1
    (raiz / "config/reglas.yaml").write_text(texto)
    (regla,) = cargar_config(raiz).reglas["usuario1"]
    assert regla.categoria == "Ocio/Arte: varios"
    assert regla.coincide("L'ARTE*UNO")


def test_lee_solo_gastos_e_ingresos_categorizados(raiz):
    def t(tipo, descripcion, categoria):
        return {"type": tipo, "description": descripcion, "category_name": categoria}

    partes = [
        t("withdrawal", "KIOSCO", "Alimentos"),
        t("withdrawal", "KIOSCO", "Alimentos"),
        t("transfer", "PAGO TARJETA", "Tarjetas"),
        t("transfer", "PAGO TARJETA", "Tarjetas"),
        t("deposit", "SIN CATEGORIA", None),
    ]
    pedidos = []

    def responder(req):
        pedidos.append(req)
        datos = [{"id": "1", "attributes": {"transactions": partes}}]
        return httpx.Response(200, json={"data": datos, "meta": {"pagination": {"total_pages": 1}}})

    p = servicio.proponer_reglas(
        cargar_config(raiz),
        "usuario1",
        date(2026, 1, 1),
        date(2026, 6, 30),
        transporte=httpx.MockTransport(responder),
    )
    assert reglas(p.reglas) == [("^KIOSCO", "Alimentos", 2, 2)]
    assert p.movimientos == 2
    assert [r.method for r in pedidos] == ["GET"]
    assert pedidos[0].url.path == "/api/v1/transactions"
    assert (pedidos[0].url.params["start"], pedidos[0].url.params["end"]) == (
        "2026-01-01",
        "2026-06-30",
    )


def test_comando_escribe_el_archivo_y_no_lo_pisa(raiz, monkeypatch):
    monkeypatch.chdir(raiz)
    propuesta = proponer(historial(("KIOSCO", "Alimentos"), ("KIOSCO", "Alimentos")), [])
    monkeypatch.setattr(servicio, "proponer_reglas", lambda *_, **__: propuesta)
    args = ["bootstrap-rules", "--user", "usuario1", "--desde", "2026-01-01"]

    r = CliRunner().invoke(app, args)
    assert r.exit_code == 0
    assert "1 reglas propuestas" in r.output
    archivo = raiz / "data/reglas-propuestas.yaml"
    assert "^KIOSCO" in archivo.read_text("utf-8")

    archivo.write_text("editado a mano")
    r = CliRunner().invoke(app, args)
    assert r.exit_code == 0
    assert "ya existe y no se cambió" in r.output
    assert archivo.read_text() == "editado a mano"
