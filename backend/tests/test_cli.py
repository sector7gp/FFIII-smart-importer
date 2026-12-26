from datetime import date
from decimal import Decimal

import pytest
from typer.testing import CliRunner

from ff3imp import servicio
from ff3imp.cli import app
from ff3imp.ff3 import CategoriaFF3, CuentaFF3, ErrorFF3
from ff3imp.modelo import Movimiento
from ff3imp.plan import Fila, Plan
from ff3imp.servicio import ResultadoCarga


@pytest.fixture
def correr(raiz, monkeypatch):
    monkeypatch.chdir(raiz)
    return lambda *args: CliRunner().invoke(app, args)


def test_accounts(correr, monkeypatch):
    cuentas = [
        CuentaFF3(id="1", nombre="Caja", tipo="asset", moneda="ARS", activa=True),
        CuentaFF3(id="12", nombre="Visa", tipo="asset", moneda=None, activa=False),
    ]
    monkeypatch.setattr(servicio, "listar_cuentas", lambda config, usuario: cuentas)
    r = correr("accounts", "--user", "usuario1")
    assert r.exit_code == 0
    assert r.output.splitlines() == [
        "ID  NOMBRE  TIPO   MONEDA  ACTIVA",
        "1   Caja    asset  ARS     sí",
        "12  Visa    asset  -       no",
    ]


def test_categories(correr, monkeypatch):
    categorias = [CategoriaFF3(id="3", nombre="Salud")]
    monkeypatch.setattr(servicio, "listar_categorias", lambda config, usuario: categorias)
    r = correr("categories", "--user", "usuario1")
    assert r.exit_code == 0
    assert r.output.splitlines() == ["ID  NOMBRE", "3   Salud"]


def test_error_de_configuracion(correr):
    r = correr("accounts", "--user", "usuario2")
    assert r.exit_code == 1
    assert "FF3_TOKEN_USUARIO2" in r.output


def test_error_de_firefly(correr, monkeypatch):
    def fallar(config, usuario):
        raise ErrorFF3("Firefly rechazó el token (401).")

    monkeypatch.setattr(servicio, "listar_categorias", fallar)
    r = correr("categories", "--user", "usuario1")
    assert r.exit_code == 1
    assert r.output == "Error: Firefly rechazó el token (401).\n"


@pytest.fixture
def plan_falso(monkeypatch):
    movimiento = Movimiento(
        usuario="usuario1",
        cuenta="visa",
        fuente="visa_nacion",
        archivo="x.pdf",
        fecha=date(2026, 11, 25),
        fecha_original=date(2026, 11, 25),
        descripcion="COMERCIO",
        importe=Decimal("-1234.50"),
        moneda="ARS",
        external_id="a1",
    )
    cargas = []

    def cargar(config, plan):
        cargas.append(plan)
        return ResultadoCarga(
            lote="2026-01-02T03-04-lote-001", cargados=1, errores=[], sin_intentar=0
        )

    def armar(estado):
        filas = [Fila(movimiento=movimiento, estado=estado)]
        plan = Plan(usuario="usuario1", cuenta="visa", controles=[], filas=filas)
        monkeypatch.setattr(servicio, "preparar_plan", lambda *_, **__: plan)
        monkeypatch.setattr(servicio, "cargar", cargar)
        return cargas

    return armar


ARGS = (".env", "--user", "usuario1")  # cualquier archivo que exista


def test_plan_muestra_los_nuevos(correr, plan_falso):
    cargas = plan_falso("nuevo")
    r = correr("plan", *ARGS)
    assert r.exit_code == 0
    assert "1 nuevos, 0 ya están en Firefly" in r.output
    assert "25/11/2026  COMERCIO" in r.output
    assert "-1.234,50" in r.output
    assert cargas == []


@pytest.mark.parametrize(("respuesta", "cargas"), [("n\n", 0), ("\n", 0), ("y\n", 1)])
def test_push_pide_confirmacion(raiz, monkeypatch, plan_falso, respuesta, cargas):
    monkeypatch.chdir(raiz)
    hechas = plan_falso("nuevo")
    r = CliRunner().invoke(app, ["push", *ARGS], input=respuesta)
    assert "¿Cargar 1 movimientos en https://firefly.test?" in r.output
    assert len(hechas) == cargas
    assert (r.exit_code == 0) == bool(cargas)


def test_push_con_yes_no_pregunta(correr, plan_falso):
    cargas = plan_falso("nuevo")
    r = correr("push", *ARGS, "--yes")
    assert (r.exit_code, len(cargas)) == (0, 1)
    assert "Lote: 2026-01-02T03-04-lote-001" in r.output


def test_push_sin_nada_nuevo_no_carga(correr, plan_falso):
    cargas = plan_falso("duplicado")
    r = correr("push", *ARGS, "--yes")
    assert "No hay nada para cargar" in r.output
    assert (r.exit_code, cargas) == (0, [])
