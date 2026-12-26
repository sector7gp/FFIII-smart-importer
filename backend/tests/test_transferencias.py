"""La otra cuenta de las transferencias propias. Todos los datos son inventados."""

import pytest
from firefly_falso import FIXTURES
from test_bancos import xlsx

from ff3imp import servicio
from ff3imp.config import ErrorConfig, cargar_config

REGLAS = """
        transferencias:
          - { match: "^PAGO TARJETA VISA .*SERVICIOS", cuenta: nacion }
          - { match: "^PAGO TARJETA VISA", cuenta: visa }
          - { match: "^CREDITO TITULAR", cuenta: bna }
"""


@pytest.fixture
def con(config, raiz):
    """La configuración con otros datos: `con(("texto", "reemplazo"), ...)`."""

    def _con(*cambios):
        ruta = raiz / "config/cuentas.yaml"
        texto = ruta.read_text()
        for viejo, nuevo in cambios:
            assert viejo in texto
            texto = texto.replace(viejo, nuevo)
        ruta.write_text(texto)
        return cargar_config(raiz)

    return _con


@pytest.fixture
def con_reglas(con):
    galicia = """
        { ff3_id: 6, moneda: ARS, formato: galicia_xlsx, identificadores: ["7654321"] }
"""
    bloque = """
        ff3_id: 6
        moneda: ARS
        formato: galicia_xlsx"""
    return lambda *otros: con((galicia, bloque + REGLAS), *otros)


@pytest.fixture
def otra(raiz, ff3):
    """La contraparte de un único movimiento del Galicia."""

    def _otra(config, texto, importe="-100,00", titulo="Banco Galicia - Caja Ahorro Pesos"):
        debe, haber = (importe, "0,00") if importe.startswith("-") else ("0,00", importe)
        ruta = raiz / "extracto"
        ruta.write_bytes(xlsx([("11/12/2026", texto, debe, haber, "500,00")], titulo))
        plan = servicio.preparar_plan(config, "usuario1", ruta, transporte=ff3.transporte)
        (m,) = plan.nuevos
        return m.tipo, m.contraparte

    return _otra


def test_por_regla_gana_la_primera(con_reglas, otra):
    c = con_reglas()
    assert otra(c, "PAGO TARJETA VISA OPERACION 1") == ("transferencia", "visa")
    assert otra(c, "PAGO TARJETA VISA X SERVICIOS") == ("transferencia", "nacion")
    # un concepto que sin la regla no parece una transferencia
    assert otra(c, "credito titular 123", "100,00") == ("transferencia", "bna")
    assert otra(c, "SUBTE") == ("gasto", None)


def test_sin_regla_la_unica_tarjeta_que_se_paga_desde_la_cuenta(con, otra):
    pagos = "pagos_desde: { ARS: caja, USD: caja_usd }"
    c = con((pagos, "pagos_desde: { ARS: galicia, USD: galicia_usd }"))
    assert otra(c, "PAGO TARJETA VISA OPERACION 1") == ("transferencia", "visa")
    dolares = "Banco Galicia - Caja Ahorro Dólares"
    assert otra(c, "PAGO TARJETA VISA OPERACION 1", titulo=dolares) == ("transferencia", "visa")
    # una devolución no es un pago
    assert otra(c, "PAGO TARJETA VISA OPERACION 1", "100,00") == ("transferencia", None)

    c = con(('tarjetas: ["9999"]', 'tarjetas: ["9999"], pagos_desde: { ARS: galicia }'))
    assert otra(c, "PAGO TARJETA VISA OPERACION 1") == ("transferencia", None)


def test_sin_regla_la_unica_cuenta_que_nombra_el_texto(con, otra):
    c = con(("formato: mp_csv", 'formato: mp_csv, identificadores: ["0000003100012345678901"]'))
    assert otra(c, "TRANSFERENCIA CBU 0000003100012345678901") == ("transferencia", "mp_cuenta")
    # un CUIT dice de quién es, no a qué cuenta fue
    assert otra(c, "TRANSFERENCIA CUIT 20-11111111-2") == ("transferencia", None)


def test_si_no_es_seguro_se_pregunta(con_reglas, otra):
    assert otra(con_reglas(), "RESCATE FIMA", "100,00") == ("transferencia", None)


@pytest.mark.parametrize(
    "bna",
    [
        "{ ff3_id: null, moneda: ARS, formato: bna_csv }",
        "{ ff3_id: 8, moneda: USD, formato: bna_csv }",  # no se sabe cuánto entró
    ],
)
def test_una_regla_no_alcanza_si_no_se_puede_cargar(con_reglas, otra, bna):
    c = con_reglas(
        ('{ ff3_id: 8, moneda: ARS, formato: bna_csv, identificadores: ["20-11111111-2"] }', bna)
    )
    assert otra(c, "CREDITO TITULAR", "100,00") == ("transferencia", None)


@pytest.mark.parametrize("cuenta", ["galicia", "no_existe"])
def test_regla_con_una_cuenta_invalida(con_reglas, cuenta):
    with pytest.raises(ErrorConfig, match="transferencias de galicia"):
        con_reglas(("cuenta: bna", f"cuenta: {cuenta}"))


@pytest.mark.parametrize("banco_primero", [True, False])
def test_los_pagos_de_la_tarjeta_se_cargan_una_sola_vez(con, raiz, ff3, monkeypatch, banco_primero):
    """El mismo pago figura en el banco y en el resumen, con otro texto y otra fecha."""
    monkeypatch.setattr(
        "ff3imp.lectores.texto_de_pdf", lambda _: (FIXTURES / "visa_galicia_v1.txt").read_text()
    )
    c = con(("USD: caja_usd", "USD: galicia_usd"))
    t = {"transporte": ff3.transporte}
    (raiz / "resumen.pdf").write_bytes(b"%PDF-")
    pago = [("15/10/2026", "PAGO TARJETA VISA OPERACION 1", "-10,00", "0,00", "90,00")]
    (raiz / "banco").write_bytes(xlsx(pago, "Banco Galicia - Caja Ahorro Dólares"))

    def cargar(archivo):
        plan = servicio.preparar_plan(c, "usuario1", raiz / archivo, **t)
        servicio.cargar(c, plan, **t)
        return plan

    archivos = ["banco", "resumen.pdf"]
    planes = [cargar(a) for a in (archivos if banco_primero else archivos[::-1])]
    transferencias = [x for x in ff3.transacciones if x.get("source_id") == "7"]
    assert [(x["source_id"], x["destination_id"]) for x in transferencias] == [("7", "3")]
    assert (transferencias[0]["amount"], transferencias[0]["foreign_amount"]) == ("10.00", "0.01")
    assert planes[1].nuevos == [] or banco_primero

    # los centavos de la tarjeta quedan en cero, incluido el del pago que cargó el banco
    centavos = 0
    for x in ff3.transacciones:
        if x.get("source_id") == "7":
            centavos += 1
        elif x["amount"] == "0.01" and x.get("foreign_currency_code") == "USD":
            centavos += 1 if x["type"] == "deposit" else -1
        elif x["description"] == "Ajuste consumos en dólar":
            centavos += round(float(x["amount"]) * 100) * (1 if x["type"] == "deposit" else -1)
    assert centavos == 0
