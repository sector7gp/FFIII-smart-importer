"""Traduce un Movimiento al cuerpo que espera Firefly III (PLAN.md §10)."""

from typing import Any

from ff3imp.config import Cuenta, ErrorConfig, Usuario
from ff3imp.modelo import Movimiento
from ff3imp.plan import CENTAVO

ETIQUETA = "ff3imp"
# Una sola cuenta para todos los gastos: el comercio queda en la descripción.
CUENTA_GASTOS = "Gastos"


def etiqueta_de(lote_id: str) -> str:
    return f"{ETIQUETA}:{lote_id}"


def transaccion(m: Movimiento, usuario: Usuario, lote_id: str) -> dict[str, Any]:
    propia = usuario.cuentas[m.cuenta]
    otra = usuario.cuentas[m.contraparte] if m.contraparte else None
    sale = m.importe < 0
    cuerpo: dict[str, Any] = {
        "date": m.fecha.isoformat(),
        "description": f"{m.descripcion} {m.cuota}" if m.cuota else m.descripcion,
        "external_id": m.external_id,
        "tags": [ETIQUETA, etiqueta_de(lote_id)],
        "notes": _notas(m, lote_id),
    }
    if m.categoria:
        cuerpo["category_name"] = m.categoria

    if otra is not None:
        origen, destino = (propia, otra) if sale else (otra, propia)
        cuerpo |= {
            "type": "transfer",
            "source_id": _id(origen),
            "destination_id": _id(destino),
        }
        return cuerpo | _importes(m, origen.moneda, destino.moneda)
    if sale:
        cuerpo |= {
            "type": "withdrawal",
            "source_id": _id(propia),
            "destination_name": CUENTA_GASTOS,
        }
    else:
        # Sin origen, Firefly usa la cuenta de efectivo en vez de crear una de ingresos.
        cuerpo |= {
            "type": "deposit",
            "destination_id": _id(propia),
        }
    return cuerpo | _importes(m, propia.moneda, m.moneda)


def _importes(m: Movimiento, moneda: str, moneda_ext: str) -> dict[str, str]:
    """Una cuenta en pesos no admite un importe solo en dólares: del lado en pesos va un centavo."""

    def en(cual: str) -> str:
        return f"{abs(m.importe) if cual == m.moneda else CENTAVO:.2f}"

    importes = {"currency_code": moneda, "amount": en(moneda)}
    if moneda_ext != moneda:
        importes |= {"foreign_currency_code": moneda_ext, "foreign_amount": en(moneda_ext)}
    return importes


def _id(cuenta: Cuenta) -> str:
    if cuenta.ff3_id is None:
        raise ErrorConfig("A una de las cuentas le falta su cuenta de Firefly (ff3_id).")
    return cuenta.ff3_id


def _notas(m: Movimiento, lote_id: str) -> str:
    partes = [f"Fuente: {m.archivo}", f"lote {lote_id}"]
    if m.comprobante:
        partes.append(f"comprobante {m.comprobante}")
    if m.fecha_original != m.fecha:
        partes.append(f"compra del {m.fecha_original:%d/%m/%Y}")
    return " | ".join(partes)
