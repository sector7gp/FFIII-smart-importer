from datetime import date
from decimal import Decimal

import pytest
from fabrica import crudo, lote
from pydantic import ValidationError

from ff3imp.modelo import Periodo
from ff3imp.normalizar import ErrorSaldo, controlar_saldo, fecha_ajustada, normalizar


def uno(movimiento, **campos):
    return normalizar(lote(movimiento, **campos), "usuario1", "visa")[0]


# Regla 1: fecha de cuotas


@pytest.mark.parametrize(
    ("original", "cierres", "esperada"),
    [
        # el día cae en el mes del cierre anterior
        ("2026-07-25", ("2026-11-19", "2026-12-17"), "2026-11-25"),
        # el día cae en el mes siguiente
        ("2026-07-05", ("2026-11-19", "2026-12-17"), "2026-12-05"),
        # justo el día del cierre anterior
        ("2026-07-19", ("2026-11-19", "2026-12-17"), "2026-11-19"),
        # cruza el año
        ("2026-07-05", ("2026-12-17", "2027-01-21"), "2027-01-05"),
        # el día no existe en el mes: último día
        ("2026-08-31", ("2026-11-19", "2026-12-17"), "2026-11-30"),
        ("2026-08-30", ("2027-01-31", "2027-02-28"), "2027-02-28"),
        # el día queda entre los dos cierres: ningún mes cae dentro del período
        ("2026-07-18", ("2026-11-19", "2026-12-17"), "2026-12-18"),
        # ya cae dentro del período: no cambia
        ("2026-11-28", ("2026-11-19", "2026-12-17"), "2026-11-28"),
    ],
)
def test_fecha_de_cuota(original, cierres, esperada):
    anterior, actual = map(date.fromisoformat, cierres)
    m = crudo(fecha=date.fromisoformat(original), cuota="05/12")
    periodo = Periodo(cierre_anterior=anterior, cierre_actual=actual)
    assert fecha_ajustada(m, periodo) == date.fromisoformat(esperada)


def test_sin_cuota_o_sin_periodo_la_fecha_no_cambia():
    vieja = date(2026, 7, 5)
    assert uno(crudo(fecha=vieja)).fecha == vieja
    assert uno(crudo(fecha=vieja, cuota="05/12"), periodo=None).fecha == vieja


def test_guarda_la_fecha_original():
    m = uno(crudo(fecha=date(2026, 7, 5), cuota="05/12"))
    assert (m.fecha, m.fecha_original) == (date(2026, 12, 5), date(2026, 7, 5))


# Regla 2: tarjeta 0000


@pytest.mark.parametrize(
    "descripcion",
    [
        "SU PAGO EN PESOS",
        "DEV.IMP. RG 5617",
        "TRANSFERENCIA DEUDA",
        "IIBB PERCEP-CABA 2,00%",
        "IVA RG 4240 21%",
        "DB.RG 5617 30%",
        "DB IVA $ 21%",
        "INTERESES FINANCIACION",
    ],
)
def test_pagos_y_cargos_van_con_tarjeta_0000(descripcion):
    assert uno(crudo(descripcion=descripcion)).tarjeta == "0000"


@pytest.mark.parametrize("descripcion", ["IVANA MODA", "PERSONAL FLOW", "RGB LUCES", "DBA CURSOS"])
def test_un_consumo_conserva_su_tarjeta(descripcion):
    assert uno(crudo(descripcion=descripcion)).tarjeta == "1234"


def test_sin_comprobante_va_con_tarjeta_0000():
    assert uno(crudo(comprobante=None)).tarjeta == "0000"


def test_una_cuenta_bancaria_no_lleva_tarjeta():
    m = crudo(descripcion="INTERESES", tarjeta=None, comprobante=None)
    assert uno(m, es_tarjeta=False).tarjeta is None


# Regla 4: control de saldo


def test_cierra_por_moneda():
    saldos = {"ARS": ("1000.00", "350.10"), "USD": ("0.00", "40.00")}
    movimientos = [crudo("1000.00"), crudo("-350.10"), crudo("-40.00", moneda="USD")]
    controles = controlar_saldo(lote(*movimientos, saldos=saldos))
    assert [(c.moneda, c.movimientos, c.cierra) for c in controles] == [
        ("ARS", Decimal("-649.90"), True),
        ("USD", Decimal("40.00"), True),
    ]
    assert len(normalizar(lote(*movimientos, saldos=saldos), "usuario1", "visa")) == 3


def test_un_centavo_de_diferencia_rechaza_el_lote():
    with pytest.raises(ErrorSaldo, match=r"0\.01 ARS") as e:
        uno(crudo("-100.01"), saldos={"ARS": ("0.00", "100.00")})
    assert e.value.controles[0].diferencia == Decimal("0.01")


def test_una_moneda_sin_saldo_no_pasa_sin_control():
    with pytest.raises(ErrorSaldo, match="USD"):
        uno(crudo("-40.00", moneda="USD"), saldos={"ARS": ("0.00", "0.00")})


def test_en_una_cuenta_bancaria_el_saldo_baja_con_un_gasto():
    controles = controlar_saldo(
        lote(crudo("-100.00"), es_tarjeta=False, saldos={"ARS": ("500.00", "400.00")})
    )
    assert controles[0].cierra


def test_sin_saldos_no_hay_control():
    assert controlar_saldo(lote(crudo())) == []


# Regla 5: movimientos que se compensan


def test_cargo_duplicado_y_su_reverso_se_cargan_tal_cual():
    movimientos = [crudo("-500.00"), crudo("-500.00"), crudo("500.00")]
    r = normalizar(lote(*movimientos, saldos={"ARS": ("0.00", "500.00")}), "usuario1", "visa")
    assert [m.importe for m in r] == [Decimal("-500.00"), Decimal("-500.00"), Decimal("500.00")]
    assert [m.tipo for m in r] == ["gasto", "gasto", "ingreso"]
    assert len({m.external_id for m in r}) == 3


# Limpieza


def test_limpia_descripcion_y_comprobante():
    m = uno(crudo(descripcion="  SERVICIO   WEB  USD   1.040,00 ", comprobante="12345"))
    assert (m.descripcion, m.comprobante) == ("SERVICIO WEB", "0012345")


@pytest.mark.parametrize("importe", [10.5, Decimal("10.555")])
def test_importe_invalido(importe):
    with pytest.raises(ValidationError):
        crudo(importe=importe)
