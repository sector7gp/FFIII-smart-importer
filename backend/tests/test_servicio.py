import httpx

from ff3imp import servicio
from ff3imp.config import cargar_config


def test_cada_usuario_usa_su_propio_token(raiz, monkeypatch):
    monkeypatch.setenv("FF3_TOKEN_USUARIO2", "token-dos")
    config = cargar_config(raiz)
    pedidos = []

    def responder(req):
        pedidos.append(req.headers["Authorization"])
        return httpx.Response(200, json={"data": [], "meta": {"pagination": {"total_pages": 1}}})

    transporte = httpx.MockTransport(responder)
    servicio.listar_cuentas(config, "usuario1", transporte=transporte)
    servicio.listar_categorias(config, "usuario2", transporte=transporte)
    assert pedidos == ["Bearer token-uno", "Bearer token-dos"]
