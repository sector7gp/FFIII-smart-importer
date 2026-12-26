"""Flujo completo contra un Firefly en memoria, con los resúmenes ficticios."""

import re
from pathlib import Path

import httpx
import pytest
from firefly_falso import FireflyFalso

from ff3imp import servicio
from ff3imp.config import ErrorConfig, cargar_config

FIXTURES = Path(__file__).parent / "fixtures"
CUENTAS = """
usuarios:
  usuario1:
    token_env: FF3_TOKEN_USUARIO1
    cuentas:
      caja: { ff3_id: 1, moneda: ARS, formato: null }
      caja_usd: { ff3_id: 2, moneda: USD, formato: null }
      visa:
        ff3_id: 3
        moneda: ARS
        formato: [visa_galicia_v1, visa_galicia_v2]
        tarjetas: ["1111", "2222"]
        pagos_desde: { ARS: caja, USD: caja_usd }
      nacion: { ff3_id: 4, moneda: ARS, formato: visa_nacion, tarjetas: ["9999"] }
      mp: { ff3_id: 5, moneda: ARS, formato: mp_mastercard_pdf, tarjetas: ["4444"] }
"""


@pytest.fixture
def ff3():
    return FireflyFalso()


REGLAS = """
usuario1:
  - { match: "^tienda", categoria: Hogar }
  - { match: "EJEMPLO|PAGO", categoria: Salud }
"""


@pytest.fixture
def config(raiz):
    (raiz / "config/cuentas.yaml").write_text(CUENTAS)
    (raiz / "config/reglas.yaml").write_text(REGLAS)
    return cargar_config(raiz)


@pytest.fixture
def planear(config, ff3, monkeypatch):
    monkeypatch.setattr(
        "ff3imp.lectores.texto_de_pdf", lambda ruta: (FIXTURES / f"{ruta.stem}.txt").read_text()
    )

    def _planear(formato="visa_galicia_v1", **opciones):
        archivo = Path(f"{formato}.pdf")
        return servicio.preparar_plan(
            config, "usuario1", archivo, transporte=ff3.transporte, **opciones
        )

    return _planear


@pytest.fixture
def cargar(config, ff3):
    return lambda plan: servicio.cargar(config, plan, transporte=ff3.transporte)


def previa(ff3, fecha, importe, **campos):
    """Un gasto de la Visa cargado a mano, sin external_id."""
    ff3.agregar(date=f"{fecha}T00:00:00-03:00", amount=importe, source_id="3", **campos)


def nuevos(plan):
    return [(m.descripcion, str(m.importe)) for m in plan.nuevos]


def test_el_plan_no_escribe(planear, ff3):
    assert len(planear().nuevos) == 10
    assert ff3.altas == 0


def test_reimportar_no_crea_nada(planear, cargar, ff3):
    r = cargar(planear())
    assert (r.cargados, r.errores, r.sin_intentar) == (10, [], 0)
    plan = planear()
    assert plan.nuevos == []
    assert len(plan.filas) == 10
    assert cargar(plan).cargados == 0
    assert ff3.altas == 10


def test_reimportar_reconoce_lo_que_cambio_de_fecha(planear, cargar, ff3):
    cargar(planear())
    for t in ff3.transacciones:
        t["date"] = "2020-01-01"
    assert planear().nuevos == []


def test_dos_resumenes_seguidos_dejan_el_saldo_del_ultimo(planear, cargar, ff3):
    # Saldo inicial: la deuda del resumen anterior.
    ff3.agregar(date="2026-01-01", amount="100000.00", source_id="3")
    cargar(planear("visa_galicia_v1"))
    assert ff3.saldo("3") == "-74596.48"
    cargar(planear("visa_galicia_v2"))
    assert ff3.saldo("3") == "-69010.00"


def test_todo_lleva_etiqueta_y_external_id(planear, cargar, ff3):
    r = cargar(planear())
    assert re.fullmatch(r"ff3-importer-\d{4}-\d\d-\d\d-\d{6}", r.etiqueta)
    assert all(t["tags"] == ["ff3-importer", r.etiqueta] for t in ff3.transacciones)
    assert len({t["external_id"] for t in ff3.transacciones}) == 10


def test_cuerpo_de_cada_tipo_de_movimiento(planear, cargar, ff3):
    cargar(planear())
    por_descripcion = {t["description"]: t for t in ff3.transacciones}

    def campos(descripcion, *claves):
        return tuple(por_descripcion[descripcion][c] for c in claves)

    importes = ("currency_code", "amount", "foreign_currency_code", "foreign_amount")
    cuentas = ("type", "source_id", "destination_id")

    assert campos("TIENDA EJEMPLO 07/12", "type", "source_id", "date", "amount") == (
        "withdrawal",
        "3",
        "2026-10-15",
        "65000.00",
    )
    assert campos("TIENDA EJEMPLO 07/12", "destination_name") == ("Gastos",)
    devolucion = por_descripcion["DEV.IMP. RG 5617 30%( 33333,33)"]
    assert (devolucion["type"], devolucion["destination_id"]) == ("deposit", "3")
    assert "source_name" not in devolucion
    assert "compra del 15/04/2026" in por_descripcion["TIENDA EJEMPLO 07/12"]["notes"]
    assert campos("SERVICIO WEB EJEMPLO", *importes) == ("ARS", "0.01", "USD", "6.77")
    assert campos("SU PAGO EN PESOS", *cuentas) == ("transfer", "1", "3")
    assert campos("SU PAGO EN PESOS", *importes) == ("ARS", "90000.00", None, None)
    assert campos("SU PAGO EN USD", *cuentas) == ("transfer", "2", "3")
    assert campos("SU PAGO EN USD", *importes) == ("USD", "10.00", "ARS", "0.01")


def test_ajuste_de_centavos(planear, ff3):
    # v1: un consumo y un pago en dólares se compensan solos
    assert not any("ajuste_dolares" in m.flags for m in planear("visa_galicia_v1").nuevos)
    # MP: un consumo en dólares sin pago en dólares (el pago en pesos ya está en Firefly)
    ff3.agregar(date="2026-01-02", amount="50000.00", source_id="1", destination_id="5")
    ajuste = planear("mp_mastercard_pdf", anio=2026).filas[-1].movimiento
    assert (ajuste.descripcion, str(ajuste.importe)) == ("Ajuste consumos en dólar", "0.01")
    assert ajuste.flags == ["ajuste_dolares"]


def test_el_ajuste_no_cambia_al_retomar_una_carga_cortada(planear, cargar, ff3, monkeypatch):
    texto = (FIXTURES / "visa_galicia_v1.txt").read_text()
    sin_pago = "\n".join(li for li in texto.splitlines() if "PAGO EN USD" not in li)
    sin_pago = sin_pago.replace("10,00\n", " 0,00\n", 1)
    monkeypatch.setattr("ff3imp.lectores.texto_de_pdf", lambda ruta: sin_pago)
    ff3.fallar = {10: httpx.ConnectError("corte")}
    cargar(planear())
    ff3.fallar = {}
    assert nuevos(planear())[-1] == ("Ajuste consumos en dólar", "0.01")
    cargar(planear())
    assert planear().nuevos == []


def test_reconoce_lo_cargado_a_mano(planear, ff3):
    previa(ff3, "2026-10-15", "65000.000000")
    usd = {"foreign_amount": "6.77", "foreign_currency_code": "USD"}
    previa(ff3, "2026-11-02", "0.01", **usd)
    faltan = {d for d, _ in nuevos(planear())}
    assert not faltan & {"TIENDA EJEMPLO", "SERVICIO WEB EJEMPLO"}


def test_ignora_el_ruido_decimal_de_firefly(planear, ff3):
    previa(ff3, "2026-10-15", "65000.000000000016")
    assert "TIENDA EJEMPLO" not in {d for d, _ in nuevos(planear())}


def test_una_transaccion_previa_justifica_un_solo_movimiento(planear, ff3):
    previa(ff3, "2026-10-10", "1192.99")
    assert nuevos(planear()).count(("PEAJE EJEMPLO", "-1192.99")) == 1


def test_un_consumo_igual_de_otro_dia_no_es_duplicado(planear, ff3):
    previa(ff3, "2026-10-09", "1192.99")
    previa(ff3, "2026-10-11", "1192.99")
    assert nuevos(planear()).count(("PEAJE EJEMPLO", "-1192.99")) == 2


@pytest.mark.parametrize(("fecha", "esta"), [("2026-10-20", True), ("2026-10-21", False)])
def test_un_pago_tolera_hasta_cuatro_dias(planear, ff3, fecha, esta):
    ff3.agregar(date=fecha, amount="90000.00", source_id="1", destination_id="3")
    assert (("SU PAGO EN PESOS", "90000.00") not in nuevos(planear())) == esta


def test_un_rechazo_no_frena_a_los_demas(planear, cargar, ff3):
    ff3.fallar = {2: httpx.Response(422, json={"message": "Dato inválido"})}
    r = cargar(planear())
    assert (r.cargados, r.sin_intentar) == (9, 0)
    assert "Dato inválido" in r.errores[0].mensaje
    assert len(planear().nuevos) == 1


@pytest.mark.parametrize("falla", [httpx.ConnectError("corte"), httpx.Response(500)])
def test_un_corte_frena_la_carga_y_no_reintenta(planear, cargar, ff3, falla):
    ff3.fallar = {3: falla}
    r = cargar(planear())
    assert (r.cargados, len(r.errores), r.sin_intentar) == (2, 1, 7)
    assert ff3.altas == 3


def test_pago_sin_cuenta_de_origen_configurada(planear):
    with pytest.raises(ErrorConfig, match="pagos_desde"):
        planear("mp_mastercard_pdf", anio=2026)


def test_resumen_de_otra_tarjeta(planear):
    with pytest.raises(ErrorConfig, match="tarjeta"):
        planear("visa_nacion")


def test_cuenta_que_no_acepta_el_formato(planear):
    with pytest.raises(ErrorConfig, match="'caja'"):
        planear(cuenta="caja")


def test_categorias_por_reglas(planear, cargar, ff3):
    cargar(planear())
    categorias = {t["description"]: t.get("category_name") for t in ff3.transacciones}
    # gana la primera regla que coincide, sin distinguir mayúsculas
    assert categorias["TIENDA EJEMPLO 07/12"] == "Hogar"
    assert categorias["PEAJE EJEMPLO"] == "Salud"
    # las transferencias no llevan categoría, aunque una regla coincida
    assert categorias["SU PAGO EN PESOS"] is None
    # sin regla
    assert categorias["IVA RG 4240 21%( 1000,00)"] is None


def test_marca_lo_que_queda_sin_categoria(planear):
    marcados = [m.descripcion for m in planear().nuevos if "sin_categoria" in m.flags]
    assert marcados == ["DEV.IMP. RG 5617 30%( 33333,33)", "IVA RG 4240 21%( 1000,00)"]


def test_el_ajuste_no_se_marca_sin_categoria(planear, ff3):
    ff3.agregar(date="2026-01-02", amount="50000.00", source_id="1", destination_id="5")
    ajuste = planear("mp_mastercard_pdf", anio=2026).filas[-1].movimiento
    assert (ajuste.flags, ajuste.categoria) == (["ajuste_dolares"], None)


def test_regla_con_una_categoria_que_no_existe(planear, ff3):
    ff3.categorias = ["Hogar"]
    with pytest.raises(ErrorConfig, match="no existen: Salud"):
        planear()
