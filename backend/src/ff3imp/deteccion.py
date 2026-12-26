"""De quién es un archivo y a qué cuenta corresponde (PLAN.md §14)."""

import re
from collections.abc import Callable, Mapping
from typing import Literal

from pydantic import BaseModel

from ff3imp.config import Cuenta, Usuario
from ff3imp.modelo import LotePorFuente

AsignadaPor = Literal["identificador", "formato", "usuario"]


class Deteccion(BaseModel):
    """Con `cuenta`, se asigna sola. Con `ajena`, es de otro usuario. Si no, hay que elegir entre
    `posibles`; vacía, no hay ninguna."""

    cuenta: str | None = None
    por: AsignadaPor | None = None  # cómo se asignó `cuenta`
    ajena: str | None = None
    posibles: list[str] = []


def detectar(
    lote: LotePorFuente, identidad: str, usuario: str, usuarios: Mapping[str, Usuario]
) -> Deteccion:
    """Busca la cuenta entre las que aceptan el formato, de todos los usuarios.

    Los últimos 4 de la tarjeta mandan sobre los demás identificadores: un CUIT puede figurar en
    resúmenes de cuentas distintas. Si no coincide nada, y el usuario tiene una sola cuenta
    compatible, es esa.
    """
    candidatas = [
        (nombre, clave, cuenta)
        for nombre, datos in usuarios.items()
        for clave, cuenta in datos.cuentas.items()
        if lote.fuente in cuenta.formato
    ]
    tarjetas = _tarjetas(lote)
    pruebas: tuple[Callable[[Cuenta], bool], ...] = (
        lambda c: bool(tarjetas & set(c.tarjetas)),
        lambda c: not contradice(lote, c) and any(figura(i, identidad) for i in c.identificadores),
    )
    for coincide in pruebas:
        encontradas = [(n, clave) for n, clave, cuenta in candidatas if coincide(cuenta)]
        if not encontradas:
            continue
        propias = [clave for n, clave in encontradas if n == usuario]
        if not propias:
            return Deteccion(ajena=encontradas[0][1])
        if len(encontradas) == 1:
            return Deteccion(cuenta=propias[0], por="identificador")
        return Deteccion(posibles=propias)
    posibles = compatibles(lote, usuarios[usuario])
    if len(posibles) == 1:
        return Deteccion(cuenta=posibles[0], por="formato")
    return Deteccion(posibles=posibles)


def compatibles(lote: LotePorFuente, usuario: Usuario) -> list[str]:
    """Cuentas del usuario que aceptan el formato y que el archivo no contradice."""
    return [
        clave
        for clave, cuenta in usuario.cuentas.items()
        if lote.fuente in cuenta.formato and not contradice(lote, cuenta)
    ]


def contradice(lote: LotePorFuente, cuenta: Cuenta) -> bool:
    """El archivo es de otra moneda, o nombra tarjetas y ninguna es de la cuenta."""
    if not lote.es_tarjeta and cuenta.moneda not in lote.saldos:
        return True
    del_archivo = _tarjetas(lote)
    return bool(del_archivo and cuenta.tarjetas and not del_archivo & set(cuenta.tarjetas))


def _tarjetas(lote: LotePorFuente) -> set[str]:
    return {m.tarjeta for m in lote.movimientos if m.tarjeta}


def figura(identificador: str, texto: str) -> bool:
    """Lo busca entero y sin importar los separadores: 20-12345678-9 y 20123456789 son iguales."""
    caracteres = [re.escape(c) for c in identificador if c.isalnum()]
    if not caracteres:
        return False
    patron = r"[-./ ]?".join(caracteres)
    return re.search(rf"(?<![^\W_]){patron}(?![^\W_])", texto, re.IGNORECASE) is not None
