import shutil
from pathlib import Path

import pytest

from ff3imp.config import ErrorConfig, buscar_raiz, cargar_config


def test_carga_y_normaliza(raiz):
    config = cargar_config(raiz)
    cuentas = config.usuarios["usuario1"].cuentas
    assert config.ff3_url == "https://firefly.test"
    assert cuentas["caja"].ff3_id == "7"
    assert cuentas["caja"].formato == ["galicia_xlsx"]
    assert cuentas["visa"].ff3_id is None
    assert cuentas["visa"].tarjetas == ["0123"]
    assert cuentas["fima"].formato == []
    assert config.token("usuario1").get_secret_value() == "token-uno"


def test_el_token_no_aparece_al_imprimir_la_config(raiz):
    assert "token-uno" not in repr(cargar_config(raiz))


def test_el_entorno_tiene_prioridad_sobre_el_env(raiz, monkeypatch):
    monkeypatch.setenv("FF3_TOKEN_USUARIO1", "del-entorno")
    assert cargar_config(raiz).token("usuario1").get_secret_value() == "del-entorno"


def test_token_faltante_solo_afecta_a_ese_usuario(raiz):
    config = cargar_config(raiz)
    with pytest.raises(ErrorConfig, match="FF3_TOKEN_USUARIO2"):
        config.token("usuario2")


def test_usuario_desconocido(raiz):
    with pytest.raises(ErrorConfig, match="'otro'"):
        cargar_config(raiz).token("otro")


@pytest.mark.parametrize("url", ["", "firefly.test"])
def test_url_invalida(raiz, url):
    (raiz / ".env").write_text(f"FF3_URL={url}\n")
    with pytest.raises(ErrorConfig, match="FF3_URL"):
        cargar_config(raiz)


@pytest.mark.parametrize(
    ("original", "cambio", "campo"),
    [
        ('tarjetas: ["0123"]', "tarjetas: [98761234]", "tarjetas"),
        ("formato: null", "formatos: null", "formatos"),
        ("moneda: ARS", "moneda: 98761234", "moneda"),
    ],
)
def test_error_nombra_el_campo_pero_no_el_valor(raiz, original, cambio, campo):
    ruta = raiz / "config/cuentas.yaml"
    ruta.write_text(ruta.read_text().replace(original, cambio))
    with pytest.raises(ErrorConfig, match=campo) as e:
        cargar_config(raiz)
    assert "98761234" not in str(e.value)


@pytest.mark.parametrize("contenido", ["", "usuarios: [", "- 1"])
def test_yaml_roto(raiz, contenido):
    (raiz / "config/cuentas.yaml").write_text(contenido)
    with pytest.raises(ErrorConfig, match="cuentas.yaml"):
        cargar_config(raiz)


def test_busca_la_raiz_hacia_arriba(raiz):
    subcarpeta = raiz / "backend/src"
    subcarpeta.mkdir(parents=True)
    assert buscar_raiz(subcarpeta) == raiz


def test_sin_configuracion(tmp_path):
    with pytest.raises(ErrorConfig, match="cuentas.example.yaml"):
        buscar_raiz(tmp_path)


def test_el_ejemplo_del_repo_es_valido(raiz):
    ejemplo = Path(__file__).resolve().parents[2] / "config/cuentas.example.yaml"
    shutil.copy(ejemplo, raiz / "config/cuentas.yaml")
    assert set(cargar_config(raiz).usuarios) == {"usuario1", "usuario2"}


def escribir_reglas(raiz, texto):
    (raiz / "config/reglas.yaml").write_text(texto)


def test_reglas_opcionales(raiz):
    assert cargar_config(raiz).reglas == {}


def test_carga_reglas(raiz):
    escribir_reglas(raiz, "usuario1:\n  - { match: '^osde', categoria: Salud }\nusuario2: []\n")
    (regla,) = cargar_config(raiz).reglas["usuario1"]
    assert regla.categoria == "Salud"
    assert regla.coincide("OSDE 000")
    assert not regla.coincide("PAGO OSDE")


@pytest.mark.parametrize(
    ("texto", "mensaje"),
    [
        ("usuario1:\n  - { match: '(', categoria: Salud }", "usuario1.0.match.*regex"),
        ("usuario1:\n  - { match: 'x' }", "usuario1.0.categoria"),
        ("otro: []", "usuarios desconocidos: otro"),
    ],
)
def test_reglas_invalidas(raiz, texto, mensaje):
    escribir_reglas(raiz, texto)
    with pytest.raises(ErrorConfig, match=mensaje):
        cargar_config(raiz)


@pytest.mark.parametrize("pagos", ["{ ARS: otra }", "{ USD: caja }", "{ ARS: fima }"])
def test_pagos_desde_invalido(raiz, pagos):
    ruta = raiz / "config/cuentas.yaml"
    ruta.write_text(
        ruta.read_text().replace("formato: null }", f"formato: null, pagos_desde: {pagos} }}")
    )
    with pytest.raises(ErrorConfig, match="pagos_desde de fima"):
        cargar_config(raiz)
