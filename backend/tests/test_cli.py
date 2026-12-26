import pytest
from typer.testing import CliRunner

from ff3imp import servicio
from ff3imp.cli import app
from ff3imp.ff3 import CategoriaFF3, CuentaFF3, ErrorFF3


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
