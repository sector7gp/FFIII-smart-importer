"""Registro de lotes y rollback, contra un Firefly en memoria."""

import sqlite3
from datetime import datetime, timedelta

import httpx
import pytest
from typer.testing import CliRunner

from ff3imp import servicio
from ff3imp.bd import ErrorRegistro
from ff3imp.cli import app
from ff3imp.config import ErrorConfig
from ff3imp.registro import Registro

AHORA = datetime.fromisoformat("2026-12-26T14:05:30-03:00")


@pytest.fixture
def registro(config):
    return Registro(config.datos / "ff3imp.sqlite")


@pytest.fixture
def preparar(config, ff3):
    return lambda lote, usuario="usuario1": servicio.preparar_rollback(
        config, usuario, lote, transporte=ff3.transporte
    )


@pytest.fixture
def revertir(config, ff3, preparar):
    return lambda lote: servicio.revertir(config, preparar(lote), transporte=ff3.transporte)


def ids(ff3):
    return [t["id"] for t in ff3.transacciones]


# Registro


def test_ids_de_lote_en_secuencia(registro):
    nuevos = [registro.abrir_lote("usuario1", "visa", "a.pdf", AHORA) for _ in range(2)]
    nuevos.append(registro.abrir_lote("usuario2", "otra", "b.pdf", AHORA))
    nuevos.append(registro.abrir_lote("usuario1", "visa", "a.pdf", AHORA + timedelta(minutes=1)))
    assert nuevos == [
        "2026-12-26T14-05-lote-001",
        "2026-12-26T14-05-lote-002",
        "2026-12-26T14-05-lote-003",
        "2026-12-26T14-06-lote-001",
    ]


def test_la_carga_queda_registrada(planear, cargar, ff3, registro):
    r = cargar(planear())
    lote = registro.lote(r.lote, "usuario1")
    assert (lote.usuario, lote.cuenta, lote.archivo) == ("usuario1", "visa", "visa_galicia_v1.pdf")
    assert (lote.cantidad, lote.pendientes, lote.revertido) == (10, ids(ff3), None)
    assert lote.creado.tzinfo is not None


def test_una_carga_cortada_registra_solo_lo_creado(planear, cargar, ff3, registro):
    ff3.fallar = {2: httpx.Response(422, json={}), 4: httpx.ConnectError("corte")}
    r = cargar(planear())
    assert registro.lote(r.lote, "usuario1").pendientes == ids(ff3)
    assert len(ids(ff3)) == 2


def test_sin_nada_nuevo_no_abre_un_lote(planear, cargar, config):
    cargar(planear())
    assert cargar(planear()).lote is None
    con = sqlite3.connect(config.datos / "ff3imp.sqlite")
    assert con.execute("SELECT COUNT(*) FROM lotes").fetchone() == (1,)


def test_si_el_registro_no_se_puede_abrir_no_carga_nada(planear, cargar, ff3, config):
    plan = planear()
    (config.datos / "ff3imp.sqlite").write_text("esto no es una base de datos")
    with pytest.raises(ErrorRegistro):
        cargar(plan)
    assert ff3.altas == 0


# Rollback


def test_borra_solo_lo_del_lote(planear, cargar, revertir, ff3, registro):
    ff3.agregar(date="2026-01-01", amount="1.00", source_id="3")
    primero = cargar(planear("visa_galicia_v1"))
    antes = ids(ff3)
    segundo = cargar(planear("visa_galicia_v2"))
    r = revertir(segundo.lote)
    assert (r.borradas, r.no_estaban, r.sin_tag, r.revertido) == (segundo.cargados, 0, [], True)
    assert ids(ff3) == antes
    assert registro.lote(segundo.lote, "usuario1").revertido is not None
    assert registro.lote(segundo.lote, "usuario1").pendientes == []
    assert registro.lote(primero.lote, "usuario1").revertido is None


def test_despues_del_rollback_se_puede_volver_a_cargar(planear, cargar, revertir, ff3):
    primero = cargar(planear())
    revertir(primero.lote)
    segundo = cargar(planear())
    assert segundo.cargados == 10
    assert segundo.lote != primero.lote


def test_preparar_no_borra(planear, cargar, preparar, ff3):
    p = preparar(cargar(planear()).lote)
    assert p.a_borrar == ids(ff3)
    assert ff3.borradas == []


def test_no_borra_lo_que_perdio_el_tag(planear, cargar, revertir, ff3, registro):
    lote = cargar(planear()).lote
    editada = ff3.transacciones[4]
    editada["tags"] = ["ff3imp"]
    r = revertir(lote)
    assert (r.borradas, r.sin_tag, r.revertido) == (9, [editada["id"]], False)
    assert ids(ff3) == [editada["id"]]
    assert registro.lote(lote, "usuario1").revertido is None


def test_no_borra_una_dividida_con_una_parte_sin_tag(planear, cargar, revertir, ff3):
    lote = cargar(planear()).lote
    dividida = ff3.transacciones[0]
    ff3.agregar(**(dividida | {"tags": []}))
    r = revertir(lote)
    assert r.sin_tag == [dividida["id"]]
    assert dividida["id"] not in ff3.borradas


def test_lo_borrado_a_mano_no_frena_el_rollback(planear, cargar, revertir, ff3):
    lote = cargar(planear()).lote
    del ff3.transacciones[0]
    r = revertir(lote)
    assert (r.borradas, r.no_estaban, r.revertido) == (9, 1, True)


def test_un_token_rechazado_no_se_confunde_con_borradas(
    config, planear, cargar, preparar, ff3, registro
):
    lote = cargar(planear()).lote
    plan = preparar(lote)
    ff3.token_valido = False
    r = servicio.revertir(config, plan, transporte=ff3.transporte)
    assert (r.borradas, r.no_estaban, r.revertido) == (0, 0, False)
    assert "token" in r.error
    assert len(registro.lote(lote, "usuario1").pendientes) == 10


def test_avisa_lo_que_tiene_el_tag_y_no_esta_registrado(planear, cargar, preparar, revertir, ff3):
    lote = cargar(planear()).lote
    ff3.agregar(date="2026-01-01", amount="1.00", tags=["ff3imp", f"ff3imp:{lote}"], id="999")
    assert preparar(lote).sin_registrar == ["999"]
    revertir(lote)
    assert ids(ff3) == ["999"]


@pytest.mark.parametrize("falla", [httpx.ConnectError("corte"), httpx.Response(500)])
def test_un_corte_se_puede_retomar(planear, cargar, revertir, ff3, registro, falla):
    lote = cargar(planear()).lote
    ff3.fallar_borrado = {ids(ff3)[3]: falla}
    r = revertir(lote)
    assert (r.borradas, r.revertido) == (3, False)
    assert r.error
    assert registro.lote(lote, "usuario1").revertido is None
    ff3.fallar_borrado = {}
    r = revertir(lote)
    assert (r.borradas, r.revertido) == (7, True)
    assert ids(ff3) == []


def test_el_lote_de_otro_usuario_no_existe(planear, cargar, preparar, raiz, config, ff3):
    lote = cargar(planear()).lote
    usuarios = config.usuarios | {"usuario2": config.usuarios["usuario1"]}
    tokens = config.tokens | {"usuario2": config.tokens["usuario1"]}
    otra = config.model_copy(update={"usuarios": usuarios, "tokens": tokens})
    with pytest.raises(ErrorConfig, match="usuario2 no tiene ningún lote"):
        servicio.preparar_rollback(otra, "usuario2", lote, transporte=ff3.transporte)
    with pytest.raises(ErrorConfig, match="ningún lote 'nada'"):
        preparar("nada")


# Comando


@pytest.fixture
def correr(raiz, config, ff3, monkeypatch):
    monkeypatch.chdir(raiz)
    for nombre in ("preparar_rollback", "revertir"):
        original = getattr(servicio, nombre)
        monkeypatch.setattr(
            servicio,
            nombre,
            lambda *a, _original=original: _original(*a, transporte=ff3.transporte),
        )
    return lambda lote, *args, **kw: CliRunner().invoke(
        app, ["rollback", "--lote", lote, "--user", "usuario1", *args], **kw
    )


@pytest.mark.parametrize(("respuesta", "borradas"), [("n\n", 0), ("\n", 0), ("y\n", 10)])
def test_comando_pide_confirmacion(planear, cargar, correr, ff3, respuesta, borradas):
    r = correr(cargar(planear()).lote, input=respuesta)
    assert "visa_galicia_v1.pdf" in r.output
    assert "¿Borrar 10 transacciones de https://firefly.test?" in r.output
    assert len(ff3.borradas) == borradas
    assert (r.exit_code == 0) == bool(borradas)


def test_comando_con_yes_y_lote_ya_revertido(planear, cargar, correr, ff3):
    lote = cargar(planear()).lote
    r = correr(lote, "--yes")
    assert (r.exit_code, len(ff3.borradas)) == (0, 10)
    assert "Lote revertido" in r.output
    r = correr(lote, "--yes")
    assert r.exit_code == 0
    assert "Ya se revirtió" in r.output
    assert len(ff3.borradas) == 10


def test_comando_falla_si_quedo_algo_sin_borrar(planear, cargar, correr, ff3):
    lote = cargar(planear()).lote
    ff3.transacciones[0]["tags"] = []
    r = correr(lote, "--yes")
    assert r.exit_code == 1
    assert "no tienen el tag" in r.output
    assert "Lote revertido" not in r.output
