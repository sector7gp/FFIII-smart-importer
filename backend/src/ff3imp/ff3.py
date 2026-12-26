"""Cliente de la API de Firefly III (PLAN.md §10). Uno por usuario, con su token."""

import time
from collections.abc import Callable, Iterator
from typing import Any, Self

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

INTENTOS = 4
ESPERA_MAXIMA = 30.0
POR_PAGINA = 100


class ErrorFF3(Exception):
    """Firefly no respondió lo esperado. El mensaje nunca incluye el token."""


class CuentaFF3(BaseModel):
    id: str
    nombre: str
    tipo: str
    moneda: str | None
    activa: bool


class CategoriaFF3(BaseModel):
    id: str
    nombre: str


class ClienteFF3:
    def __init__(
        self,
        url: str,
        token: SecretStr,
        *,
        transporte: httpx.BaseTransport | None = None,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self._dormir = dormir
        self._http = httpx.Client(
            base_url=f"{url.rstrip('/')}/api/v1/",
            headers={
                "Authorization": f"Bearer {token.get_secret_value()}",
                "Accept": "application/json",
            },
            timeout=30.0,
            transport=transporte,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self._http.close()

    def cuentas(self) -> list[CuentaFF3]:
        """Cuentas de activo (las tarjetas también lo son: PLAN.md §13, D6)."""
        return [
            self._modelo(
                CuentaFF3,
                id=id_,
                nombre=attrs.get("name"),
                tipo=attrs.get("type"),
                moneda=attrs.get("currency_code"),
                activa=attrs.get("active", True),
            )
            for id_, attrs in self._listar("accounts", type="asset")
        ]

    def categorias(self) -> list[CategoriaFF3]:
        return [
            self._modelo(CategoriaFF3, id=id_, nombre=attrs.get("name"))
            for id_, attrs in self._listar("categories")
        ]

    @staticmethod
    def _modelo[M: BaseModel](modelo: type[M], **campos: Any) -> M:
        try:
            return modelo(**campos)
        except ValidationError:
            raise ErrorFF3("Firefly devolvió datos con un formato inesperado.") from None

    def _listar(self, ruta: str, **params: str) -> Iterator[tuple[Any, dict[str, Any]]]:
        """Recorre todas las páginas de un listado."""
        pagina = total = 1
        while pagina <= total:
            cuerpo = self._get(ruta, {**params, "page": pagina, "limit": POR_PAGINA})
            try:
                filas = [(fila["id"], dict(fila["attributes"])) for fila in cuerpo["data"]]
                total = int(cuerpo["meta"]["pagination"]["total_pages"])
            except (KeyError, TypeError, ValueError):
                raise ErrorFF3("Firefly devolvió datos con un formato inesperado.") from None
            yield from filas
            pagina += 1

    def _get(self, ruta: str, params: dict[str, Any]) -> Any:
        """GET con reintentos ante 429, 5xx y errores de red.

        Vale solo para lecturas: reintentar un POST a ciegas podría duplicar un movimiento.
        """
        for intento in range(1, INTENTOS + 1):
            espera = float(2 ** (intento - 1))
            try:
                resp = self._http.get(ruta, params=params)
            except httpx.TransportError as e:
                error = ErrorFF3(f"No se pudo conectar con Firefly ({type(e).__name__}).")
            else:
                if resp.status_code != 429 and resp.status_code < 500:
                    return self._leer(resp)
                error = ErrorFF3(f"Firefly respondió {resp.status_code} en /{ruta}.")
                pedida = resp.headers.get("Retry-After", "")
                if pedida.isdecimal():
                    espera = float(pedida)
            if intento < INTENTOS:
                self._dormir(min(espera, ESPERA_MAXIMA))
        raise error

    @staticmethod
    def _leer(resp: httpx.Response) -> Any:
        if resp.status_code in (401, 403):
            raise ErrorFF3(f"Firefly rechazó el token ({resp.status_code}).")
        if resp.is_redirect:
            raise ErrorFF3("Firefly redirigió el pedido: revisá FF3_URL (http/https) y el token.")
        if not resp.is_success:
            raise ErrorFF3(f"Firefly respondió {resp.status_code}: revisá FF3_URL.")
        try:
            return resp.json()
        except ValueError:
            raise ErrorFF3("La respuesta no es JSON: revisá FF3_URL.") from None
