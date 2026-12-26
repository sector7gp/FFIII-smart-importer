"""Extractos de cuentas. Todos los datos son inventados."""

import io
from datetime import date
from decimal import Decimal

import openpyxl
import pytest

from ff3imp import lectores, servicio
from ff3imp.config import ErrorConfig, cargar_config
from ff3imp.lectores import ErrorLectura, FormatoDesconocido, abrir
from ff3imp.lectores.base import tabla_de_xlsx
from ff3imp.normalizar import controlar_saldo

COLUMNAS = ["Fecha", "Movimiento", "Débito", "Crédito", "Saldo Parcial", "Comentarios"]
# Del más nuevo al más viejo, como los entrega el banco.
GALICIA = [
    ("14/12/2026", " COMPRA DEBITO\n CAFE EJEMPLO\n A1", "-1.500,00", "0,00", "8500,00"),
    ("14/12/2026", " COMPRA DEBITO\n CAFE EJEMPLO\n A1", "-1.500,00", "0,00", "10000"),
    ("11/12/2026", " PAGO TARJETA VISA\n OPERACION 1", "-2.000,00", "0,00", "11500,00"),
    ("10/12/2026", " HONORARIOS\n EMPRESA EJEMPLO\n", "0,00", "3.500,50", "13500,0"),
]
# El saldo es el previo a cada movimiento.
BNA = """Fecha,Comprobante,Concepto,Monto,Saldo
03/12/2026,0,RENDIMIENTO DIARIO PESOS,"$ 0,50","$ 500,00"
02/12/2026,15533,DB TRANSF - CUIT/CUIL: 20111111112,"$ -5.000,00","$ 5.500,00"
01/12/2026,15532,DB TRANSF - CUIT/CUIL: 27222222223,"$ -500,00","$ 6.000,00"
"""
MP = """INITIAL_BALANCE;CREDITS;DEBITS;FINAL_BALANCE
1.000,00;250,10;-100,00;1.150,10

RELEASE_DATE;TRANSACTION_TYPE;REFERENCE_ID;TRANSACTION_NET_AMOUNT;PARTIAL_BALANCE
19-12-2026;Rendimientos ;111;250,10;1.250,10
20-12-2026;Pago COMERCIO EJEMPLO;222;-100,00;1.150,10
"""


def xlsx(filas=GALICIA, titulo="Banco Galicia - Caja Ahorro Pesos", columnas=COLUMNAS):
    libro = openpyxl.Workbook()
    for fila in ([titulo], ["Nro. de Cuenta: ...7654321"], columnas, *filas):
        libro.active.append(fila)
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


@pytest.fixture
def guardar(raiz):
    def _guardar(contenido, nombre="extracto"):
        ruta = raiz / nombre
        ruta.write_bytes(contenido if isinstance(contenido, bytes) else contenido.encode())
        return ruta

    return _guardar


@pytest.fixture
def leer(guardar):
    return lambda contenido: abrir(guardar(contenido)).leer("extracto")


def resumen(lote):
    return [(m.fecha.day, m.descripcion, str(m.importe), m.comprobante) for m in lote.movimientos]


# Lectura


def test_galicia(leer):
    lote = leer(xlsx())
    assert (lote.fuente, lote.es_tarjeta) == ("galicia_xlsx", False)
    assert resumen(lote) == [
        (10, "HONORARIOS EMPRESA EJEMPLO", "3500.50", None),
        (11, "PAGO TARJETA VISA OPERACION 1", "-2000.00", None),
        (14, "COMPRA DEBITO CAFE EJEMPLO A1", "-1500.00", None),
        (14, "COMPRA DEBITO CAFE EJEMPLO A1", "-1500.00", None),
    ]
    (c,) = controlar_saldo(lote)
    assert (c.moneda, c.cierra) == ("ARS", True)
    assert (c.saldo_anterior, c.saldo_actual) == (Decimal("9999.50"), Decimal("8500.00"))


def test_galicia_en_dolares(leer):
    lote = leer(xlsx(titulo="Banco Galicia - Caja Ahorro Dólares"))
    assert list(lote.saldos) == ["USD"]
    assert {m.moneda for m in lote.movimientos} == {"USD"}


def test_bna(leer):
    lote = leer(BNA)
    assert lote.fuente == "bna_csv"
    assert resumen(lote) == [
        (1, "DB TRANSF - CUIT/CUIL: 27222222223", "-500.00", "15532"),
        (2, "DB TRANSF - CUIT/CUIL: 20111111112", "-5000.00", "15533"),
        (3, "RENDIMIENTO DIARIO PESOS", "0.50", None),
    ]
    (c,) = controlar_saldo(lote)
    assert (c.saldo_anterior, c.saldo_actual, c.cierra) == (Decimal(6000), Decimal("500.50"), True)
    assert leer("\ufeff" + BNA) == lote


def test_mp(leer):
    lote = leer(MP)
    assert lote.fuente == "mp_csv"
    assert resumen(lote) == [
        (19, "Rendimientos", "250.10", "111"),
        (20, "Pago COMERCIO EJEMPLO", "-100.00", "222"),
    ]
    assert all(c.cierra for c in controlar_saldo(lote))


@pytest.mark.parametrize(
    "contenido",
    [
        xlsx([GALICIA[0], GALICIA[2], GALICIA[3]]),
        BNA.replace("-5.000,00", "-4.000,00"),
        MP.replace("222;-100,00", "222;-90,00"),
    ],
)
def test_si_falta_algo_el_saldo_no_cierra(leer, contenido):
    assert not all(c.cierra for c in controlar_saldo(leer(contenido)))


@pytest.mark.parametrize(
    "contenido",
    [
        xlsx([("31/02/2026", "X", "0,00", "1,00", "1,00")]),
        xlsx([("01/02/2026", "X", "0,00", "uno", "1,00")]),
        xlsx([]),
        xlsx(titulo="Banco Galicia - Caja Ahorro"),
        b"PK\x03\x04 cortado",
        BNA.splitlines()[0],
        BNA + "04/12/2026,0\n",
        MP.splitlines()[0],
        MP.replace("PARTIAL_BALANCE", "OTRA"),
        MP + "20-12-2026;Pago\n",
    ],
)
def test_archivos_ilegibles(leer, contenido):
    with pytest.raises(ErrorLectura):
        leer(contenido)


@pytest.mark.parametrize(
    "contenido", ["", "a,b,c", b"\x00\x01\x02", xlsx(titulo="Otro banco"), xlsx(columnas=["A"])]
)
def test_formatos_desconocidos(leer, contenido):
    with pytest.raises(FormatoDesconocido):
        leer(contenido)


def test_un_excel_que_se_infla_no_se_abre(guardar, monkeypatch):
    monkeypatch.setattr("ff3imp.lectores.base._MAX_XLSX", 100)
    with pytest.raises(ErrorLectura, match="grande"):
        tabla_de_xlsx(guardar(xlsx()))


def test_la_identidad_no_incluye_los_movimientos(guardar):
    # nombran cuentas y CUIT de otras personas, que podrían ser del otro usuario
    identidad = abrir(guardar(xlsx())).identidad
    assert "7654321" in identidad
    assert "EMPRESA" not in identidad
    assert abrir(guardar(BNA)).identidad == ""
    assert len(lectores.LECTORES_CSV) == 2


# Subida


def subir(config, contenido):
    contenido = contenido if isinstance(contenido, bytes) else contenido.encode()
    return servicio.subir_archivo(config, "usuario1", "extracto", contenido)


def test_subir_detecta_la_cuenta_y_el_periodo(config):
    s = subir(config, xlsx())
    assert (s.estado, s.cuenta) == ("listo_para_revisar", "galicia")
    assert (s.periodo.desde, s.periodo.hasta) == (date(2026, 12, 10), date(2026, 12, 14))


@pytest.mark.parametrize(("moneda", "cuenta"), [("Pesos", "galicia"), ("Dólares", "galicia_usd")])
def test_galicia_se_resuelve_por_la_moneda(config, raiz, moneda, cuenta):
    cuentas = raiz / "config/cuentas.yaml"
    cuentas.write_text(cuentas.read_text().replace('["7654321"]', "[]"))
    s = subir(cargar_config(raiz), xlsx(titulo=f"Banco Galicia - Caja Ahorro {moneda}"))
    assert (s.estado, s.cuenta) == ("listo_para_revisar", cuenta)
    assert (s.cuenta_asignada_por, s.cuentas_posibles) == ("formato", [])


@pytest.fixture
def dos_galicia(raiz):
    """Otra cuenta en pesos que acepta el mismo formato."""
    cuentas = raiz / "config/cuentas.yaml"
    otra = "      galicia2: { ff3_id: 10, moneda: ARS, formato: galicia_xlsx }\n"
    cuentas.write_text(cuentas.read_text().rstrip() + "\n" + otra)
    return cargar_config(raiz)


def test_un_identificador_decide_pero_la_cuenta_se_puede_cambiar(config, dos_galicia):
    s = subir(dos_galicia, xlsx())
    assert (s.cuenta, s.cuenta_asignada_por) == ("galicia", "identificador")
    assert s.cuentas_posibles == ["galicia", "galicia2"]  # la de dólares, no


def test_cambiar_la_cuenta_arma_otro_plan(config, dos_galicia, ff3):
    t = {"transporte": ff3.transporte}
    # en galicia2 ya está cargado a mano
    ff3.agregar(date="2026-12-10", amount="3500.50", destination_id="10")
    s = subir(dos_galicia, xlsx())
    s, filas = servicio.ver_plan(dos_galicia, "usuario1", s.id, **t)
    assert s.resumen.duplicados == 0
    servicio.corregir_movimiento(
        dos_galicia, "usuario1", s.id, filas[0].id, {"excluido": True}, **t
    )

    # la misma no borra nada
    s = servicio.asignar_cuenta(dos_galicia, "usuario1", s.id, "galicia")
    assert (s.cuenta_asignada_por, s.resumen.excluidos) == ("usuario", 1)

    s = servicio.asignar_cuenta(dos_galicia, "usuario1", s.id, "galicia2")
    assert (s.cuenta, s.resumen) == ("galicia2", None)
    with pytest.raises(servicio.EstadoInvalido):  # hay que pedir el plan de nuevo
        servicio.iniciar_carga(dos_galicia, "usuario1", s.id)
    s, filas = servicio.ver_plan(dos_galicia, "usuario1", s.id, **t)
    assert (s.resumen.duplicados, s.resumen.excluidos) == (1, 0)
    assert {f.movimiento.cuenta for f in filas} == {"galicia2"}


def test_con_algo_cargado_no_se_cambia_la_cuenta_hasta_revertir(config, dos_galicia, ff3):
    t = {"transporte": ff3.transporte}
    s = subir(dos_galicia, xlsx())
    servicio.ver_plan(dos_galicia, "usuario1", s.id, **t)
    servicio.iniciar_carga(dos_galicia, "usuario1", s.id)
    servicio.ejecutar_carga(dos_galicia, "usuario1", s.id, **t)
    s = servicio.ver_subida(dos_galicia, "usuario1", s.id)
    # el pago de la tarjeta queda pendiente: falta indicar la otra cuenta
    assert (s.estado, s.resultado.cargados) == ("listo_para_revisar", 3)
    assert s.cuentas_posibles == []
    with pytest.raises(servicio.EstadoInvalido):
        servicio.asignar_cuenta(dos_galicia, "usuario1", s.id, "galicia2")

    p = servicio.preparar_rollback(dos_galicia, "usuario1", s.resultado.lotes[0].lote_id, **t)
    servicio.revertir(dos_galicia, p, **t)
    s = servicio.ver_subida(dos_galicia, "usuario1", s.id)
    assert s.cuentas_posibles == ["galicia", "galicia2"]
    s = servicio.asignar_cuenta(dos_galicia, "usuario1", s.id, "galicia2")
    assert (s.cuenta, s.resultado) == ("galicia2", None)


def test_si_la_cuenta_cambia_mientras_se_arma_el_plan_no_se_mezclan(
    config, dos_galicia, ff3, monkeypatch
):
    s = subir(dos_galicia, xlsx())
    comparar = servicio._comparar

    def cambiar_en_el_medio(*args):
        plan = comparar(*args)
        if args[2] == "galicia":
            servicio.asignar_cuenta(dos_galicia, "usuario1", s.id, "galicia2")
        return plan

    monkeypatch.setattr(servicio, "_comparar", cambiar_en_el_medio)
    visto, filas = servicio.ver_plan(dos_galicia, "usuario1", s.id, transporte=ff3.transporte)
    assert visto.cuenta == "galicia2"
    assert {f.movimiento.cuenta for f in filas} == {"galicia2"}


# Duplicados y transferencias


@pytest.fixture
def plan(config, guardar, ff3):
    def _plan(contenido, cuenta=None):
        return servicio.preparar_plan(
            config, "usuario1", guardar(contenido), cuenta=cuenta, transporte=ff3.transporte
        )

    return _plan


@pytest.fixture
def cargar_web(config, ff3):
    """Sube, confirma que nada es transferencia salvo lo indicado, y carga."""

    def _cargar(contenido, contrapartes=None):
        s = subir(config, contenido)
        t = {"transporte": ff3.transporte}
        _, filas = servicio.ver_plan(config, "usuario1", s.id, **t)
        for f in filas:
            m = f.movimiento
            if "posible_transferencia" in m.flags and f.estado == "nuevo":
                otra = (contrapartes or {}).get(m.descripcion)
                servicio.corregir_movimiento(
                    config, "usuario1", s.id, f.id, {"contraparte": otra}, **t
                )
        servicio.iniciar_carga(config, "usuario1", s.id)
        servicio.ejecutar_carga(config, "usuario1", s.id, **t)
        s = servicio.ver_subida(config, "usuario1", s.id)
        assert s.estado == "cargado", s.resultado
        return s.resultado.cargados

    return _cargar


def nuevos(plan):
    return [(m.fecha.day, m.descripcion) for m in plan.nuevos]


def test_reimportar_no_crea_nada(cargar_web, ff3):
    assert cargar_web(xlsx()) == 4
    assert cargar_web(xlsx()) == 0
    assert len(ff3.transacciones) == 4


@pytest.mark.parametrize("cambio", [{"date": "2026-06-01"}, {"destination_id": "99"}])
def test_lo_que_se_movio_a_mano_en_firefly_se_reconoce(cargar_web, plan, ff3, cambio):
    cargar_web(xlsx())
    ff3.transacciones[0].update(cambio)
    assert nuevos(plan(xlsx(), "galicia")) == []


def test_lo_que_se_borro_a_mano_en_firefly_se_puede_volver_a_cargar(cargar_web, plan, ff3):
    cargar_web(xlsx())
    ff3.transacciones.pop(0)
    assert nuevos(plan(xlsx(), "galicia")) == [(10, "HONORARIOS EMPRESA EJEMPLO")]


def test_lo_del_fin_de_semana_cambia_de_fecha_y_no_se_repite(cargar_web, plan):
    # bajado el domingo 13, y otra vez el lunes: ahora figura con fecha del lunes
    domingo = [("13/12/2026", " COMPRA\n CAFE\n A1", "-100,00", "0,00", "900,00")]
    lunes = [("14/12/2026", " COMPRA\n A1\n CAFE", "-100,00", "0,00", "900,00")]
    assert cargar_web(xlsx(domingo)) == 1
    assert nuevos(plan(xlsx(lunes), "galicia")) == []


def test_un_consumo_igual_de_otro_dia_no_es_duplicado(cargar_web, plan):
    # viernes y lunes: dos viajes distintos, en extractos distintos
    viernes = [("11/12/2026", " SUBTE", "-100,00", "0,00", "900,00")]
    lunes = [("14/12/2026", " SUBTE", "-100,00", "0,00", "800,00")]
    assert cargar_web(xlsx(viernes)) == 1
    assert len(nuevos(plan(xlsx(lunes), "galicia"))) == 1
    assert len(nuevos(plan(xlsx(lunes + viernes), "galicia"))) == 1


def test_dos_rescates_iguales_en_extractos_distintos(cargar_web, plan):
    viernes = [("11/12/2026", " RESCATE FIMA", "0,00", "100,00", "100,00")]
    lunes = [("14/12/2026", " RESCATE FIMA", "0,00", "100,00", "200,00")]
    assert cargar_web(xlsx(viernes), {"RESCATE FIMA": "caja"}) == 1
    assert len(nuevos(plan(xlsx(lunes), "galicia"))) == 1


def test_el_otro_lado_de_una_transferencia_no_se_carga(cargar_web, plan, ff3):
    # la cargó ff3imp desde el Galicia; en el BNA figura al otro día y con otro texto
    galicia = [("01/12/2026", " INGRESO DE DINERO A CUENTA PROPIA", "0,00", "5.000,00", "5000,00")]
    assert cargar_web(xlsx(galicia), {"INGRESO DE DINERO A CUENTA PROPIA": "bna"}) == 1
    assert nuevos(plan(BNA)) == [
        (1, "DB TRANSF - CUIT/CUIL: 27222222223"),
        (3, "RENDIMIENTO DIARIO PESOS"),
    ]


def test_un_gasto_con_el_importe_de_una_transferencia_no_es_duplicado(cargar_web, plan):
    galicia = [("01/12/2026", " INGRESO DE DINERO A CUENTA PROPIA", "0,00", "500,00", "500,00")]
    assert cargar_web(xlsx(galicia), {"INGRESO DE DINERO A CUENTA PROPIA": "bna"}) == 1
    assert (1, "DB TRANSF - CUIT/CUIL: 27222222223") in nuevos(plan(BNA))


def test_las_posibles_transferencias_se_marcan(plan, config, ff3):
    p = plan(BNA)
    assert [m.tipo for m in p.nuevos] == ["gasto", "transferencia", "ingreso"]
    with pytest.raises(ErrorConfig, match="desde la web"):
        servicio.cargar(config, p, transporte=ff3.transporte)
    assert ff3.altas == 0


def test_una_salida_posible_transferencia_es_un_gasto_hasta_confirmarla(config, ff3):
    s = subir(config, xlsx())
    _, filas = servicio.ver_plan(config, "usuario1", s.id, transporte=ff3.transporte)
    pago = next(f.movimiento for f in filas if "PAGO TARJETA" in f.movimiento.descripcion)
    assert (pago.tipo, pago.flags) == ("gasto", ["posible_transferencia"])
