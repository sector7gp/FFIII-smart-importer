"""Categorías (PLAN.md §9). Por ahora solo con reglas; la caché y Haiku van después."""

from collections.abc import Collection, Sequence

from ff3imp.config import ErrorConfig, Regla
from ff3imp.modelo import Movimiento
from ff3imp.plan import AJUSTE

SIN_CATEGORIA = "sin_categoria"


def validar_reglas(reglas: Sequence[Regla], categorias: Collection[str]) -> None:
    """Las reglas solo pueden usar categorías que ya existen en Firefly: nunca se crean."""
    if faltan := sorted({r.categoria for r in reglas} - set(categorias)):
        raise ErrorConfig(f"reglas.yaml usa categorías que no existen: {', '.join(faltan)}.")


def categorizar(m: Movimiento, reglas: Sequence[Regla]) -> Movimiento:
    """Aplica la primera regla que coincide. Las transferencias y el ajuste no llevan categoría."""
    if m.tipo == "transferencia" or AJUSTE in m.flags:
        return m
    for regla in reglas:
        if regla.coincide(m.descripcion):
            return m.model_copy(update={"categoria": regla.categoria})
    return m.model_copy(update={"flags": [*m.flags, SIN_CATEGORIA]})
