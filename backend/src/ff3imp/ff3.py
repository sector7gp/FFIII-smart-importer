"""Cliente de la API de Firefly III (PLAN.md §10). Uno por usuario, con su token."""

import time
from collections.abc import Callable, Iterable, Iterator
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Self

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

INTENTOS = 4
ESPERA_MAXIMA = 30.0
POR_PAGINA = 100


class ErrorFF3(Exception):
    """Firefly no respondió lo esperado. El mensaje nunca incluye el token."""


class RechazoFF3(ErrorFF3):
    """Firefly rechazó un alta por sus datos: las demás pueden seguir."""


class NoExisteFF3(ErrorFF3):
    """La transacción pedida no existe."""


class NoAutorizadoFF3(ErrorFF3):
    """Firefly respondió 401: rechazó el token o, en un pedido por id, no existe."""


class CuentaFF3(BaseModel):
    id: str
    nombre: str
    tipo: str
    moneda: str | None
    activa: bool


class CategoriaFF3(BaseModel):
    id: str
    nombre: str


class UsuarioFF3(BaseModel):
    id: str
    email: str


class TransaccionFF3(BaseModel):
    """Una transacción vista desde una cuenta."""

    fecha: date
    # Importe con signo (negativo = sale de la cuenta), también en la moneda extranjera si tiene.
    importes: dict[str, Decimal]
    external_id: str | None
    descripcion: str = ""
    es_transferencia: bool = False
    etiquetas: list[str] = []


class Categorizada(BaseModel):
    descripcion: str
    categoria: str


class ClienteFF3:
    def __init__(
        self,
        url: str,
        token: SecretStr,
        *,
        transporte: httpx.BaseTransport | None = None,
        dormir: Callable[[float], None] = time.sleep,
        espera: float = 30.0,
        intentos: int = INTENTOS,
    ) -> None:
        self._dormir = dormir
        self._intentos = intentos
        self._http = httpx.Client(
            base_url=f"{url.rstrip('/')}/api/v1/",
            headers={
                "Authorization": f"Bearer {token.get_secret_value()}",
                "Accept": "application/json",
            },
            timeout=espera,
            transport=transporte,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self._http.close()

    def usuario(self) -> UsuarioFF3:
        """El dueño del token."""
        try:
            datos = self._get("about/user", {})["data"]
            return self._modelo(UsuarioFF3, id=datos["id"], email=datos["attributes"]["email"])
        except (KeyError, TypeError):
            raise ErrorFF3("Firefly devolvió datos con un formato inesperado.") from None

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

    def transacciones(self, cuenta_id: str, desde: date, hasta: date) -> list[TransaccionFF3]:
        filas = self._listar(
            f"accounts/{cuenta_id}/transactions", start=desde.isoformat(), end=hasta.isoformat()
        )
        try:
            return [_transaccion(t, cuenta_id) for t in _partes(filas)]
        except (KeyError, TypeError, ValueError, ArithmeticError):
            raise ErrorFF3("Firefly devolvió datos con un formato inesperado.") from None

    def categorizadas(self, desde: date, hasta: date) -> list[Categorizada]:
        """Gastos e ingresos que ya tienen categoría, de todas las cuentas."""
        filas = self._listar("transactions", start=desde.isoformat(), end=hasta.isoformat())
        return [
            self._modelo(
                Categorizada, descripcion=t.get("description"), categoria=t["category_name"]
            )
            for t in _partes(filas)
            if t.get("category_name") and t.get("type") in ("withdrawal", "deposit")
        ]

    def ids_con_etiqueta(self, etiqueta: str, creadas_desde: date) -> set[str]:
        """Ids de las transacciones que tienen la etiqueta.

        Solo por etiqueta, Firefly recorre todo lo que tenga alguna y tarda minutos.
        """
        consulta = f'tag_is:"{etiqueta}" created_at_after:"{creadas_desde.isoformat()}"'
        filas = self._listar("search/transactions", query=consulta)
        return {str(id_) for id_, atributos in filas if _todas_con(etiqueta, atributos)}

    def tiene_etiqueta(self, id_: str, etiqueta: str) -> bool:
        """Si es una transacción dividida, la tienen que tener todas sus partes."""
        try:
            atributos = self._get(f"transactions/{id_}", {})["data"]["attributes"]
            return _todas_con(etiqueta, atributos)
        except NoAutorizadoFF3:
            # Firefly responde lo mismo si no existe que si el token no sirve. Si el token
            # tampoco sirve para esto otro, el error sale de acá.
            self._get("about", {})
            raise NoExisteFF3(f"La transacción {id_} no existe en Firefly.") from None
        except (AttributeError, KeyError, TypeError):
            raise ErrorFF3("Firefly devolvió datos con un formato inesperado.") from None

    def borrar(self, id_: str) -> None:
        try:
            resp = self._http.delete(f"transactions/{id_}")
        except httpx.TransportError as e:
            raise ErrorFF3(f"Se cortó la conexión con Firefly ({type(e).__name__}).") from None
        self._verificar(resp)

    def crear(self, transaccion: dict[str, Any]) -> str:
        """Crea una transacción y devuelve su id.

        Sin reintentos: repetirla a ciegas podría duplicarla.
        """
        cuerpo = {
            "error_if_duplicate_hash": True,
            "apply_rules": True,
            "transactions": [transaccion],
        }
        try:
            resp = self._http.post("transactions", json=cuerpo)
        except httpx.TransportError as e:
            raise ErrorFF3(
                f"Se cortó la conexión con Firefly ({type(e).__name__}): no se sabe si el último"
                " movimiento se cargó. Al volver a cargar se comprueba."
            ) from None
        if resp.status_code == 422:
            raise RechazoFF3(f"Firefly rechazó el movimiento: {_mensaje(resp)}")
        try:
            return str(self._leer(resp)["data"]["id"])
        except (KeyError, TypeError):
            raise ErrorFF3("Firefly creó el movimiento pero no informó su id.") from None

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
        for intento in range(1, self._intentos + 1):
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
            if intento < self._intentos:
                self._dormir(min(espera, ESPERA_MAXIMA))
        raise error

    @staticmethod
    def _verificar(resp: httpx.Response) -> None:
        if resp.status_code == 401:
            raise NoAutorizadoFF3("Firefly rechazó el token (401).")
        if resp.status_code == 403:
            raise ErrorFF3("Firefly rechazó el token (403).")
        if resp.is_redirect:
            raise ErrorFF3("Firefly redirigió el pedido: revisá FF3_URL (http/https) y el token.")
        if not resp.is_success:
            raise ErrorFF3(f"Firefly respondió {resp.status_code}: revisá FF3_URL.")

    @classmethod
    def _leer(cls, resp: httpx.Response) -> Any:
        cls._verificar(resp)
        try:
            return resp.json()
        except ValueError:
            raise ErrorFF3("La respuesta no es JSON: revisá FF3_URL.") from None


def _partes(filas: Iterable[tuple[Any, dict[str, Any]]]) -> Iterator[dict[str, Any]]:
    """Firefly agrupa las transacciones divididas: las recorre de a una."""
    for _, atributos in filas:
        yield from atributos.get("transactions", [])


def _todas_con(etiqueta: str, atributos: dict[str, Any]) -> bool:
    partes = atributos.get("transactions") or []
    return bool(partes) and all(etiqueta in (t.get("tags") or []) for t in partes)


def _transaccion(t: dict[str, Any], cuenta_id: str) -> TransaccionFF3:
    signo = -1 if str(t["source_id"]) == cuenta_id else 1
    importes = {t["currency_code"]: signo * _centavos(t["amount"])}
    if t.get("foreign_amount") and t.get("foreign_currency_code"):
        importes[t["foreign_currency_code"]] = signo * _centavos(t["foreign_amount"])
    return TransaccionFF3(
        fecha=date.fromisoformat(t["date"][:10]),
        importes=importes,
        external_id=t.get("external_id") or None,
        descripcion=t.get("description") or "",
        es_transferencia=t.get("type") == "transfer",
        etiquetas=t.get("tags") or [],
    )


def _centavos(importe: str) -> Decimal:
    # Firefly puede devolver ruido de punto flotante: 518165.830000000016.
    return Decimal(importe).quantize(Decimal("0.01"), ROUND_HALF_UP)


def _mensaje(resp: httpx.Response) -> str:
    try:
        return str(resp.json()["message"])[:200]
    except (KeyError, TypeError, ValueError):
        return "sin detalle"
