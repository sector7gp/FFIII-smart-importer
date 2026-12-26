import httpx
import pytest
from pydantic import SecretStr

from ff3imp.ff3 import INTENTOS, ClienteFF3, ErrorFF3


def pagina(filas, actual=1, total=1):
    return httpx.Response(
        200,
        json={
            "data": [{"id": id_, "attributes": attrs} for id_, attrs in filas],
            "meta": {"pagination": {"current_page": actual, "total_pages": total}},
        },
    )


@pytest.fixture
def armar():
    """Cliente con transporte mock. `esperas` junta los segundos que habría dormido."""

    def _armar(responder):
        esperas = []
        cliente = ClienteFF3(
            "https://firefly.test",
            SecretStr("token-uno"),
            transporte=httpx.MockTransport(responder),
            dormir=esperas.append,
        )
        return cliente, esperas

    return _armar


def test_cuentas(armar):
    pedidos = []

    def responder(req):
        pedidos.append(req)
        caja = {"name": "Caja", "type": "asset", "currency_code": "ARS", "active": True}
        vieja = {"name": "Vieja", "type": "asset", "currency_code": None, "active": False}
        return pagina([("1", caja), ("2", vieja)])

    cuentas = armar(responder)[0].cuentas()

    assert [(c.id, c.nombre, c.moneda, c.activa) for c in cuentas] == [
        ("1", "Caja", "ARS", True),
        ("2", "Vieja", None, False),
    ]
    assert pedidos[0].method == "GET"
    assert pedidos[0].url.path == "/api/v1/accounts"
    assert pedidos[0].url.params["type"] == "asset"
    assert pedidos[0].headers["Authorization"] == "Bearer token-uno"


def test_categorias_recorre_todas_las_paginas(armar):
    def responder(req):
        n = int(req.url.params["page"])
        return pagina([(str(n), {"name": f"Cat {n}"})], actual=n, total=3)

    categorias = armar(responder)[0].categorias()
    assert [c.nombre for c in categorias] == ["Cat 1", "Cat 2", "Cat 3"]


def test_listado_vacio(armar):
    assert armar(lambda _: pagina([], total=0))[0].categorias() == []


@pytest.mark.parametrize(
    ("falla", "espera"),
    [
        (httpx.Response(503), 1.0),
        (httpx.Response(429, headers={"Retry-After": "7"}), 7.0),
        (httpx.Response(429, headers={"Retry-After": "9999"}), 30.0),
        (httpx.ConnectError("sin red"), 1.0),
    ],
)
def test_reintenta_y_se_recupera(armar, falla, espera):
    respuestas = iter([falla, pagina([("1", {"name": "Salud"})])])

    def responder(_):
        r = next(respuestas)
        if isinstance(r, Exception):
            raise r
        return r

    cliente, esperas = armar(responder)
    assert len(cliente.categorias()) == 1
    assert esperas == [espera]


def test_se_rinde_despues_de_varios_intentos(armar):
    cliente, esperas = armar(lambda _: httpx.Response(500))
    with pytest.raises(ErrorFF3, match="500"):
        cliente.categorias()
    assert esperas == [1.0, 2.0, 4.0]
    assert len(esperas) == INTENTOS - 1


@pytest.mark.parametrize(
    ("respuesta", "mensaje"),
    [
        (httpx.Response(401), "token"),
        (httpx.Response(302, headers={"Location": "/login"}), "redirigió"),
        (httpx.Response(404), "FF3_URL"),
        (httpx.Response(200, text="<html>"), "JSON"),
        (httpx.Response(200, json={"data": []}), "inesperado"),
        (httpx.Response(200, json=[]), "inesperado"),
        (pagina([("1", {})]), "inesperado"),
    ],
)
def test_errores_sin_reintento_y_sin_token(armar, respuesta, mensaje):
    cliente, esperas = armar(lambda _: respuesta)
    with pytest.raises(ErrorFF3, match=mensaje) as e:
        cliente.categorias()
    assert esperas == []
    assert "token-uno" not in str(e.value)
