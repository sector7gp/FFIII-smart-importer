"""La otra cuenta de una transferencia entre cuentas propias (PLAN.md §8)."""

import re

from ff3imp.config import Cuenta, Usuario
from ff3imp.deteccion import figura
from ff3imp.modelo import Movimiento

_PAGO_DE_TARJETA = re.compile(r"^PAGO (DE RESUMEN )?TARJETA\b", re.IGNORECASE)
_CUENTAS_PROPIAS = re.compile(
    r"^(PAGO (DE RESUMEN )?TARJETA|(RESCATE|SUSCRIPCION) FIMA|INGRESO DE DINERO|EXTRACCION"
    r"|TRANSF(ERENCIA|\.)? (DE )?(CTAS?|CUENTAS?) PROPIAS?|COMPRA BURSATIL|COMP\. TITULOS"
    r"|WITHDRAWAL TO)\b",
    re.IGNORECASE,
)


def entre_cuentas_propias(m: Movimiento, usuario: Usuario) -> bool:
    """En un extracto de cuenta: por una regla, por el concepto o porque nombra un dato propio."""
    if m.tarjeta is not None:
        return False
    propios = [i for c in usuario.cuentas.values() for i in c.identificadores]
    return (
        _por_regla(m, usuario) is not None
        or bool(_CUENTAS_PROPIAS.match(m.descripcion))
        or any(figura(i, m.descripcion) for i in propios)
    )


def otra_cuenta(m: Movimiento, usuario: Usuario) -> str | None:
    """La otra cuenta, o None si no es segura: ante la duda, la elige el usuario.

    Primero las reglas de cuentas.yaml. Si ninguna coincide, la única cuenta que nombra el texto,
    o la única tarjeta que se paga desde esta.
    """
    if (clave := _por_regla(m, usuario)) is not None:
        candidatas = [clave]
    else:
        otras = {k: c for k, c in usuario.cuentas.items() if k != m.cuenta}
        candidatas = [
            k
            for k, c in otras.items()
            if any(figura(i, m.descripcion) for i in c.identificadores if not _es_cuit(i))
        ]
        if not candidatas and m.importe < 0 and _PAGO_DE_TARJETA.match(m.descripcion):
            candidatas = [k for k, c in otras.items() if c.pagos_desde.get(m.moneda) == m.cuenta]
    if len(candidatas) != 1:
        return None
    cuenta = usuario.cuentas[candidatas[0]]
    valida = cuenta.ff3_id is not None and admite(cuenta, m)
    return candidatas[0] if valida else None


def admite(otra: Cuenta, m: Movimiento) -> bool:
    """Se sabe qué importe va en la otra cuenta: es de la misma moneda, o es una tarjeta en pesos
    que se paga en dólares desde esta, donde va un centavo."""
    return otra.moneda == m.moneda or otra.pagos_desde.get(m.moneda) == m.cuenta


def _por_regla(m: Movimiento, usuario: Usuario) -> str | None:
    reglas = usuario.cuentas[m.cuenta].transferencias
    return next((r.cuenta for r in reglas if r.coincide(m.descripcion)), None)


def _es_cuit(identificador: str) -> bool:
    """Un CUIT dice de quién es la cuenta, no cuál es."""
    return len(re.sub(r"\D", "", identificador)) == 11
