"""Cambios sobre el plan guardado de una subida. No usa ni Firefly ni la base."""

from collections.abc import Collection, Mapping, Sequence
from typing import Any

from ff3imp.categorizar import SIN_CATEGORIA
from ff3imp.config import Cuenta
from ff3imp.ff3 import TransaccionFF3
from ff3imp.modelo import LotePorFuente
from ff3imp.plan import AJUSTE, POSIBLE_TRANSFERENCIA, Plan, ajuste_dolares, duplicados
from ff3imp.subidas import EstadoInvalido, FilaSubida
from ff3imp.transferencias import admite


class DatosInvalidos(Exception):
    def __init__(self, campo: str, detalle: str, mensaje: str = "Hay datos inválidos.") -> None:
        self.campo = campo
        self.detalle = detalle
        self.mensaje = mensaje
        super().__init__(mensaje)


def filas_de(plan: Plan) -> list[FilaSubida]:
    filas = []
    for i, f in enumerate(plan.filas, 1):
        m = f.movimiento
        if m.tipo == "transferencia" and m.contraparte is None:
            # Falta saber la otra cuenta: la tiene que indicar el usuario.
            tipo = "ingreso" if m.importe > 0 else "gasto"
            m = m.model_copy(update={"tipo": tipo, "flags": [POSIBLE_TRANSFERENCIA]})
        filas.append(
            FilaSubida(
                id=f"m_{i}",
                movimiento=m,
                estado=f.estado,
                categoria_origen=f.categoria_origen,
                compensa=f.compensa,
            )
        )
    return filas


def corregir(
    fila: FilaSubida, cambios: Mapping[str, Any], clave: str, cuentas: Mapping[str, Cuenta]
) -> FilaSubida:
    """Aplica los campos de `cambios`: categoria, excluido y contraparte."""
    if AJUSTE in fila.movimiento.flags:
        raise EstadoInvalido(AJUSTE)
    if fila.cargado:
        raise EstadoInvalido("cargado")
    if fila.estado == "duplicado":
        raise EstadoInvalido("duplicado")

    if "excluido" in cambios:
        estado = "excluido" if cambios["excluido"] else "nuevo"
        fila = fila.model_copy(update={"estado": estado})
    if "contraparte" in cambios:
        fila = _con_contraparte(fila, cambios["contraparte"], clave, cuentas)
    if "categoria" in cambios:
        fila = _con_categoria(fila, cambios["categoria"])
    return fila


def _con_contraparte(
    fila: FilaSubida, contraparte: str | None, clave: str, cuentas: Mapping[str, Cuenta]
) -> FilaSubida:
    m = fila.movimiento
    if contraparte is None:
        flags = [f for f in m.flags if f != POSIBLE_TRANSFERENCIA]
        if m.tipo != "transferencia":
            # Confirma que no es una transferencia; la categoría que tenga queda.
            if m.categoria is None and SIN_CATEGORIA not in flags:
                flags.append(SIN_CATEGORIA)
            return _con(fila, flags=flags)
        tipo = "ingreso" if m.importe > 0 else "gasto"
        return _con(fila, tipo=tipo, contraparte=None, flags=[*flags, SIN_CATEGORIA])

    cuenta = cuentas.get(contraparte)
    if cuenta is None:
        raise DatosInvalidos("contraparte", f"No existe la cuenta «{contraparte}».")
    if contraparte == clave:
        raise DatosInvalidos("contraparte", "Tiene que ser otra cuenta.")
    if cuenta.ff3_id is None:
        raise DatosInvalidos("contraparte", "A esa cuenta le falta el ff3_id en cuentas.yaml.")
    if not admite(cuenta, m):
        # El extracto no dice cuánto salió en la otra moneda.
        raise DatosInvalidos("contraparte", f"La cuenta tiene que ser en {m.moneda}.")
    flags = [f for f in m.flags if f not in (SIN_CATEGORIA, POSIBLE_TRANSFERENCIA)]
    fila = _con(fila, tipo="transferencia", contraparte=contraparte, categoria=None, flags=flags)
    return fila.model_copy(update={"categoria_origen": None})


def _con_categoria(fila: FilaSubida, categoria: str | None) -> FilaSubida:
    m = fila.movimiento
    if m.tipo == "transferencia":
        if categoria is None:
            return fila
        raise DatosInvalidos("categoria", "Una transferencia no lleva categoría.")
    flags = [f for f in m.flags if f != SIN_CATEGORIA]
    if categoria is None:
        flags.append(SIN_CATEGORIA)
    fila = _con(fila, categoria=categoria, flags=flags)
    return fila.model_copy(update={"categoria_origen": "manual" if categoria else None})


def _con(fila: FilaSubida, **campos: Any) -> FilaSubida:
    return fila.model_copy(update={"movimiento": fila.movimiento.model_copy(update=campos)})


def recontrolar(
    filas: Sequence[FilaSubida],
    existentes: Collection[TransaccionFF3],
    ids_importados: Collection[str],
) -> list[FilaSubida]:
    """Pasa a `duplicado` lo que falta cargar y ya apareció en Firefly."""
    # Van todas, aunque no se carguen: cada transacción de Firefly justifica una sola.
    movimientos = [f.movimiento for f in filas if AJUSTE not in f.movimiento.flags]
    propios, coincidentes = duplicados(movimientos, existentes, ids_importados)
    ids = {*ids_importados, *(t.external_id for t in existentes if t.external_id)}

    def revisar(f: FilaSubida) -> FilaSubida:
        id_ = f.movimiento.external_id
        if not f.pendiente or id_ not in propios | coincidentes | ids:
            return f
        return f.model_copy(update={"estado": "duplicado", "compensa": id_ not in coincidentes})

    return [revisar(f) for f in filas]


def con_ajuste(
    filas: Sequence[FilaSubida], lote: LotePorFuente, usuario: str, clave: str, cuenta: Cuenta
) -> list[FilaSubida]:
    """Recalcula el ajuste de centavos según lo que se va a cargar."""
    resto = [f for f in filas if AJUSTE not in f.movimiento.flags]
    if any(not f.pendiente for f in filas if f not in resto):
        return list(filas)  # ya está en Firefly
    a_compensar = [f.movimiento for f in resto if f.compensa and f.estado != "excluido"]
    ajuste = ajuste_dolares(lote, usuario, clave, cuenta, a_compensar)
    if ajuste is None:
        return resto
    return [*resto, FilaSubida(id="m_ajuste", movimiento=ajuste, estado="nuevo")]
