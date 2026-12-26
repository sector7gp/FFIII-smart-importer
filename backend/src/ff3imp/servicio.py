"""Operaciones del importador. La CLI y la API solo llaman a estas funciones."""

import httpx

from ff3imp.config import Config
from ff3imp.ff3 import CategoriaFF3, ClienteFF3, CuentaFF3


def _cliente(config: Config, usuario: str, transporte: httpx.BaseTransport | None) -> ClienteFF3:
    return ClienteFF3(config.ff3_url, config.token(usuario), transporte=transporte)


def listar_cuentas(
    config: Config, usuario: str, *, transporte: httpx.BaseTransport | None = None
) -> list[CuentaFF3]:
    with _cliente(config, usuario, transporte) as ff3:
        return ff3.cuentas()


def listar_categorias(
    config: Config, usuario: str, *, transporte: httpx.BaseTransport | None = None
) -> list[CategoriaFF3]:
    with _cliente(config, usuario, transporte) as ff3:
        return ff3.categorias()
