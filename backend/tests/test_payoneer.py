"""Reporte de Payoneer. Todos los datos son inventados."""

from decimal import Decimal

import pytest

from ff3imp import servicio
from ff3imp.config import cargar_config
from ff3imp.lectores import ErrorLectura, FormatoDesconocido, abrir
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


# Monthly report: los mismos movimientos, con otras columnas, textos y orden.

ENCABEZADO_MENSUAL = (
    "Transaction Date,Transaction Time,Time Zone,Transaction ID,Description,Credit Amount,"
    "Debit Amount,Currency,Transfer Amount,Transfer Amount Currency,Status,Running Balance,"
    "Additional Description,Store Name,Source,Target,Reference ID\n"
)


def mensual(dia, texto, credito, debito, saldo, *, hora="10:00:00", zona="UTC", estado="Completed"):
    return (
        f"{dia},{hora},{zona},ID-{saldo},{texto},{credito},{debito},USD,99999,ARS,{estado},"
        f"{saldo},Detalle,Tienda,ORIGEN-1,DESTINO-2,REFERENCIA-3\n"
    )


FILAS_MENSUAL = [
    mensual("12/02/2026", "Tienda", "", "1.50", "1249.00"),
    mensual("12/02/2026", "Tienda", "", "1.50", "1247.50", hora="11:00:00"),
    mensual("12/03/2026", "Transferencia bancaria", "", '"1,000.00"', "247.50"),
]
MENSUAL = ENCABEZADO_MENSUAL + "".join(FILAS_MENSUAL)
DICIEMBRE = (
    ENCABEZADO
    + RETIRO.format("247.5")
    + CARGO.replace("04:00:00", "05:00:00").replace("1249.0", "1247.5")
    + CARGO
)


@pytest.mark.parametrize("filas", [FILAS_MENSUAL, FILAS_MENSUAL[::-1]], ids=["viejo", "nuevo"])
def test_reporte_mensual_en_cualquier_orden(leer, filas):
    lote = leer(ENCABEZADO_MENSUAL + "".join(filas))
    assert lote.fuente == "payoneer_csv"
    assert [(str(m.fecha), m.descripcion, m.importe, m.moneda) for m in lote.movimientos] == [
        ("2026-12-02", "Tienda", Decimal("-1.5"), "USD"),
        ("2026-12-02", "Tienda", Decimal("-1.5"), "USD"),
        ("2026-12-03", "Transferencia bancaria", Decimal("-1000"), "USD"),
    ]
    (c,) = controlar_saldo(lote)
    assert (c.saldo_anterior, c.saldo_actual, c.cierra) == (
        Decimal("1250.5"),
        Decimal("247.5"),
        True,
    )


def test_reporte_mensual_al_que_le_falta_una_fila(leer):
    (c,) = controlar_saldo(leer(MENSUAL.replace(FILAS_MENSUAL[1], "")))
    assert not c.cierra


def test_el_signo_del_debito_no_importa(leer):
    assert leer(MENSUAL.replace(",1.50,", ",-1.50,")).movimientos == leer(MENSUAL).movimientos


@pytest.mark.parametrize(
    ("viejo", "nuevo", "mensaje"),
    [
        ("UTC", "EST", "zona horaria"),
        ("12/03/2026", "11/03/2026", "más de un mes"),
        ("12/03/2026", "12-03-2026", "fecha inválida"),
        (",1.50,", ",,", "sin importe"),
        ("Completed", "Pending", "no tiene movimientos"),
        (",REFERENCIA-3", "", "incompleta"),
    ],
)
def test_reporte_mensual_que_no_se_reconoce(leer, viejo, nuevo, mensaje):
    with pytest.raises(ErrorLectura, match=mensaje) as e:
        leer(MENSUAL.replace(viejo, nuevo))
    assert not any(dato in str(e.value) for dato in ("ORIGEN", "DESTINO", "REFERENCIA"))


@pytest.mark.parametrize("contenido", [PAYONEER, MENSUAL], ids=["transaction", "monthly"])
def test_encabezado_desconocido(leer, contenido):
    with pytest.raises(FormatoDesconocido):
        leer(contenido.replace("Description", "Details", 1))


@pytest.fixture
def planear(config, raiz, ruta, ff3):
    cuentas = raiz / "config/cuentas.yaml"
    cuentas.write_text(
        cuentas.read_text().rstrip()
        + "\n      payoneer:\n        { ff3_id: 10, moneda: USD, formato: payoneer_csv,"
        + ' transferencias: [{ match: "^(withdrawal|transferencia)", cuenta: galicia_usd }] }\n'
    )
    config = cargar_config(raiz)

    def _planear(contenido, cargar=False):
        plan = servicio.preparar_plan(
            config, "usuario1", ruta(contenido), transporte=ff3.transporte
        )
        if cargar:
            assert servicio.cargar(config, plan, transporte=ff3.transporte).errores == []
        return [f.estado for f in plan.filas]

    return _planear


@pytest.mark.parametrize(
    ("primero", "segundo"), [(DICIEMBRE, MENSUAL), (MENSUAL, DICIEMBRE)], ids=["T-M", "M-T"]
)
def test_los_dos_reportes_no_duplican(planear, ff3, primero, segundo):
    assert planear(primero, cargar=True) == ["nuevo"] * 3
    assert planear(primero) == ["duplicado"] * 3
    assert planear(segundo) == ["duplicado"] * 3
    assert not any(dato in str(ff3.transacciones) for dato in ("ORIGEN", "DESTINO", "REFERENCIA"))


def test_un_retiro_descripto_como_gasto_no_se_duplica(planear):
    planear(DICIEMBRE, cargar=True)
    otro_texto = MENSUAL.replace("Transferencia bancaria", "Banco")
    assert planear(otro_texto) == ["duplicado"] * 3


def test_dos_iguales_con_uno_solo_cargado(planear):
    """El que falta es el de texto distinto, aunque venga primero."""
    planear(ENCABEZADO + CARGO, cargar=True)
    filas = [
        mensual("12/02/2026", "Otra cosa", "", "1.50", "1250.50"),
        mensual("12/02/2026", "Card charge TIENDA", "", "1.50", "1249.00"),
    ]
    assert planear(ENCABEZADO_MENSUAL + "".join(filas)) == ["nuevo", "duplicado"]
