"""Categorías (PLAN.md §9): reglas, después lo recordado y por último Haiku."""

from collections.abc import Collection, Mapping, Sequence
from typing import Literal

from ff3imp.bootstrap import comercio
from ff3imp.config import ErrorConfig, Regla
from ff3imp.modelo import Movimiento
from ff3imp.plan import AJUSTE

SIN_CATEGORIA = "sin_categoria"
Origen = Literal["regla", "cache", "haiku", "manual"]


def validar_reglas(reglas: Sequence[Regla], categorias: Collection[str]) -> None:
    """Las reglas solo pueden usar categorías que ya existen en Firefly: nunca se crean."""
    if faltan := sorted({r.categoria for r in reglas} - set(categorias)):
        raise ErrorConfig(f"reglas.yaml usa categorías que no existen: {', '.join(faltan)}.")


def categorizar(
    m: Movimiento,
    reglas: Sequence[Regla],
    recordadas: Mapping[str, str],
    de_haiku: Mapping[str, str] | None = None,
) -> tuple[Movimiento, Origen | None]:
    """Gana la primera regla que coincide; si no hay, lo recordado del comercio.

    `de_haiku`: lo que Haiku contestó recién, también por comercio.

    Las transferencias y el ajuste no llevan categoría.
    """
    if m.tipo == "transferencia" or AJUSTE in m.flags:
        return m, None
    for regla in reglas:
        if regla.coincide(m.descripcion):
            return m.model_copy(update={"categoria": regla.categoria}), "regla"
    nombre = comercio(m.descripcion)
    if categoria := recordadas.get(nombre):
        return m.model_copy(update={"categoria": categoria}), "cache"
    if categoria := (de_haiku or {}).get(nombre):
        return m.model_copy(update={"categoria": categoria}), "haiku"
    return m.model_copy(update={"flags": [*m.flags, SIN_CATEGORIA]}), None
