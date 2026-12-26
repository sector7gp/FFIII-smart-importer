"""Reporte de Payoneer. Todos los datos son inventados."""

from decimal import Decimal

import pytest

from ff3imp import servicio
from ff3imp.config import cargar_config
from ff3imp.lectores import ErrorLectura, abrir
from ff3imp.normalizar import controlar_saldo

ENCABEZADO = (
    "Currency,Payout method,Transaction date,Transaction time,Time zone,"
    "Credit amount,Debit amount,Status,Running balance,Description\n"
)
RETIRO = "USD,USD balance,12-03-2026,15:00:00,UTC,0,-1000,Completed,{},Withdrawal to BANCO (1234)\n"
CARGO = "USD,USD balance,12-02-2026,04:00:00,UTC,0,-1.5,Completed,1249.0,Card charge (TIENDA)\n"
COBRO = 'USD,USD balance,11-26-2026,01:00:00,UTC,"1,200.50",0,Completed,1250.5,Payment EMPRESA\n'
PAYONEER = ENCABEZADO + RETIRO.format("249") + CARGO + COBRO


@pytest.fixture
def ruta(raiz):
    def _ruta(contenido):
        archivo = raiz / "payoneer.csv"
        archivo.write_text(contenido)
        return archivo

    return _ruta


@pytest.fixture
def leer(ruta):
    return lambda contenido: abrir(ruta(contenido)).leer("payoneer.csv")


def test_lee_los_movimientos(leer):
    lote = leer(PAYONEER)
    assert (lote.fuente, lote.es_tarjeta) == ("payoneer_csv", False)
    assert [(str(m.fecha), m.descripcion, m.importe, m.moneda) for m in lote.movimientos] == [
        ("2026-11-26", "Payment EMPRESA", Decimal("1200.50"), "USD"),
        ("2026-12-02", "Card charge (TIENDA)", Decimal("-1.5"), "USD"),
        ("2026-12-03", "Withdrawal to BANCO (1234)", Decimal("-1000"), "USD"),
    ]
    (c,) = controlar_saldo(lote)
    assert (c.saldo_anterior, c.saldo_actual, c.cierra) == (Decimal(50), Decimal(249), True)


def test_si_falta_una_fila_el_saldo_no_cierra(leer):
    (c,) = controlar_saldo(leer(PAYONEER.replace(CARGO, "")))
    assert not c.cierra


def test_lo_que_no_se_completo_no_se_carga(leer):
    pendiente = CARGO.replace("Completed", "Pending")
    lote = leer(ENCABEZADO + pendiente + RETIRO.format("249"))
    assert [m.descripcion for m in lote.movimientos] == ["Withdrawal to BANCO (1234)"]


@pytest.mark.parametrize(
    ("viejo", "nuevo", "mensaje"),
    [
        ("12-03-2026", "31-12-2026", "fecha"),
        ("-1000", "-1.000,5", "incompleta"),
        ('"1,200.50"', '"1.200,50"', "importe"),
        ("USD,USD balance,12-02", "EUR,EUR balance,12-02", "moneda"),
        ("Completed", "Pending", "no tiene movimientos"),
    ],
)
def test_datos_que_no_se_reconocen(leer, viejo, nuevo, mensaje):
    with pytest.raises(ErrorLectura, match=mensaje):
        leer(PAYONEER.replace(viejo, nuevo))


@pytest.mark.parametrize(
    ("regla", "otra"), [("", None), ("^withdrawal to", "galicia_usd")], ids=["sin", "con"]
)
def test_un_retiro_es_una_transferencia(config, raiz, ruta, ff3, regla, otra):
    cuentas = raiz / "config/cuentas.yaml"
    reglas = f'[{{ match: "{regla}", cuenta: galicia_usd }}]' if regla else "[]"
    cuentas.write_text(
        cuentas.read_text().rstrip()
        + "\n      payoneer:\n        { ff3_id: 10, moneda: USD, formato: payoneer_csv,"
        + f" transferencias: {reglas} }}\n"
    )
    plan = servicio.preparar_plan(
        cargar_config(raiz), "usuario1", ruta(PAYONEER), transporte=ff3.transporte
    )
    assert plan.cuenta == "payoneer"
    assert [(m.tipo, m.contraparte) for m in plan.nuevos] == [
        ("ingreso", None),
        ("gasto", None),
        ("transferencia", otra),
    ]
