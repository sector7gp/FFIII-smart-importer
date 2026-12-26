from datetime import date

import pytest
from fabrica import crudo

from ff3imp.dedup import descripcion_normalizada, external_ids


def ids(*movimientos, usuario="usuario1", cuenta="visa"):
    return external_ids(usuario, cuenta, movimientos)


def test_es_estable():
    # Si este valor cambia, todo lo ya cargado en Firefly dejaría de reconocerse.
    assert ids(crudo(comprobante="0123456")) == ["1ddc2bab8804e9cbaab90d99de0596852b6ec74d"]


@pytest.mark.parametrize(
    "cambio",
    [
        {"fecha": date(2026, 11, 26)},
        {"comprobante": "654321"},
        {"importe": "-100.01"},
        {"importe": "100.00"},
        {"moneda": "USD"},
        {"descripcion": "OTRO"},
        {"cuota": "05/12"},
    ],
)
def test_cambia_con_cada_dato(cambio):
    assert ids(crudo()) != ids(crudo(**cambio))


def test_cambia_con_usuario_y_cuenta():
    assert len({ids(crudo())[0], ids(crudo(), usuario="u2")[0], ids(crudo(), cuenta="c2")[0]}) == 3


def test_dos_cuotas_de_la_misma_compra_no_son_duplicados():
    compra = {"fecha": date(2026, 7, 5), "descripcion": "TIENDA"}
    assert ids(crudo(**compra, cuota="05/12")) != ids(crudo(**compra, cuota="06/12"))


def test_identicos_en_el_extracto_se_distinguen_y_se_repiten_al_reimportar():
    gemelos = [crudo(comprobante=None), crudo(comprobante=None)]
    primera = ids(*gemelos)
    assert len(set(primera)) == 2
    assert ids(*gemelos) == primera
    assert ids(gemelos[0], crudo(descripcion="OTRO"), gemelos[1])[::2] == primera


@pytest.mark.parametrize(
    "variante",
    [
        "2-Tienda Ñandú",
        "TIENDA  ÑANDÚ Cuota 03/03",
        "TIENDA ÑANDU C.03/03",
        " tienda ñandú ",
    ],
)
def test_descripcion_normalizada_ignora_diferencias_entre_importaciones(variante):
    assert descripcion_normalizada(variante) == "TIENDA NANDU"
