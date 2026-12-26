"""Plan de carga: qué es nuevo, qué ya está en Firefly y qué se va a crear (PLAN.md §7 y §8)."""

import hashlib
import re
from collections.abc import Collection, Iterable
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from ff3imp.config import Cuenta, ErrorConfig, Usuario
from ff3imp.deteccion import contradice
from ff3imp.ff3 import TransaccionFF3
from ff3imp.modelo import ControlSaldo, LotePorFuente, Movimiento
from ff3imp.normalizar import SIN_TARJETA, controlar_saldo, normalizar

# Un pago figura en el resumen y en el banco con fechas que pueden diferir.
TOLERANCIA_PAGOS = timedelta(days=4)
CENTAVO = Decimal("0.01")
AJUSTE = "ajuste_dolares"

_PAGO = re.compile(r"^(SU PAGO|PAGO DEL RESUMEN)\b", re.IGNORECASE)


class Fila(BaseModel):
    movimiento: Movimiento
    estado: Literal["nuevo", "duplicado"]
    categoria_origen: str | None = None
    # Cuenta para el ajuste de centavos: todo, salvo lo que ya estaba en Firefly por otra vía.
    compensa: bool = True


class Plan(BaseModel):
    usuario: str
    cuenta: str
    controles: list[ControlSaldo]
    filas: list[Fila]

    @property
    def nuevos(self) -> list[Movimiento]:
        return [f.movimiento for f in self.filas if f.estado == "nuevo"]


def armar_plan(
    lote: LotePorFuente,
    nombre_usuario: str,
    clave: str,
    usuario: Usuario,
    existentes: Collection[TransaccionFF3],
    ids_importados: Collection[str],
) -> Plan:
    """`existentes`: lo que tiene la cuenta en Firefly. `ids_importados`: lo que cargó ff3imp."""
    cuenta = usuario.cuentas[clave]
    if contradice(lote, cuenta):
        raise ErrorConfig("El resumen es de una tarjeta que no está en la cuenta elegida.")
    tarjeta = cuenta.tarjetas[0] if len(cuenta.tarjetas) == 1 else None
    movimientos = [
        _como_transferencia(m, cuenta) if _es_pago(m) else m
        for m in normalizar(lote, nombre_usuario, clave, tarjeta)
    ]
    propios, coincidentes = duplicados(movimientos, existentes, ids_importados)

    filas = [
        Fila(
            movimiento=m,
            estado="duplicado" if m.external_id in propios | coincidentes else "nuevo",
            compensa=m.external_id not in coincidentes,
        )
        for m in movimientos
    ]
    # El ajuste compensa todo lo que carga ff3imp, incluso lo cargado en un intento anterior.
    a_compensar = [m for m in movimientos if m.external_id not in coincidentes]
    ids = {*ids_importados, *(t.external_id for t in existentes)}
    if ajuste := ajuste_dolares(lote, nombre_usuario, clave, cuenta, a_compensar):
        estado = "duplicado" if ajuste.external_id in ids else "nuevo"
        filas.append(Fila(movimiento=ajuste, estado=estado))

    return Plan(usuario=nombre_usuario, cuenta=clave, controles=controlar_saldo(lote), filas=filas)


def verificar_contrapartes(plan: Plan) -> None:
    for m in plan.nuevos:
        if m.tipo == "transferencia" and m.contraparte is None:
            raise ErrorConfig(
                f"Falta indicar en cuentas.yaml desde qué cuenta se paga {plan.cuenta}"
                f" en {m.moneda} (pagos_desde)."
            )


def duplicados(
    movimientos: Collection[Movimiento],
    existentes: Collection[TransaccionFF3],
    ids_importados: Collection[str],
) -> tuple[set[str], set[str]]:
    """Movimientos que ya están en Firefly: los que tienen nuestro id y los que coinciden."""
    ids = {*ids_importados, *(t.external_id for t in existentes if t.external_id)}
    propios = {m.external_id for m in movimientos if m.external_id in ids}
    # Lo que cargó ff3imp se reconoce por id: solo lo demás se compara por fecha e importe.
    previas = [t for t in existentes if t.external_id not in propios.union(ids_importados)]
    return propios, _coincidentes([m for m in movimientos if m.external_id not in ids], previas)


def rango(lote: LotePorFuente) -> tuple[date, date]:
    """Fechas entre las que hay que buscar en Firefly los movimientos de un lote."""
    fechas = [m.fecha for m in lote.movimientos]
    if lote.periodo:
        # Las cuotas de compras viejas se cargan con una fecha del período.
        fechas = [f for f in fechas if f >= lote.periodo.cierre_anterior - timedelta(days=31)]
        fechas += [lote.periodo.cierre_anterior, lote.periodo.cierre_actual]
    margen = TOLERANCIA_PAGOS + timedelta(days=3)
    return min(fechas) - margen, max(fechas) + margen


def _coincidentes(
    movimientos: Iterable[Movimiento], existentes: Iterable[TransaccionFF3]
) -> set[str]:
    """Movimientos que ya están en Firefly sin nuestro id: misma fecha e importe.

    Cada transacción de Firefly justifica un solo movimiento. En los pagos se tolera una
    diferencia de días; en los consumos no, porque los importes repetidos (peajes,
    suscripciones) harían pasar por cargado uno que no lo está.
    """
    libres = list(existentes)
    encontrados = set()
    # Los de fecha exacta eligen primero, para que un pago no les saque su transacción.
    for tolerancia in (timedelta(0), TOLERANCIA_PAGOS):
        for m in movimientos:
            if m.external_id in encontrados or (tolerancia and not _es_pago(m)):
                continue
            candidatas = [
                t
                for t in libres
                if abs(t.fecha - m.fecha) <= tolerancia and t.importes.get(m.moneda) == m.importe
            ]
            if candidatas:
                libres.remove(min(candidatas, key=lambda t: abs(t.fecha - m.fecha)))
                encontrados.add(m.external_id)
    return encontrados


def _es_pago(m: Movimiento) -> bool:
    return m.tarjeta == SIN_TARJETA and m.importe > 0 and bool(_PAGO.match(m.descripcion))


def _como_transferencia(m: Movimiento, cuenta: Cuenta) -> Movimiento:
    return m.model_copy(
        update={"tipo": "transferencia", "contraparte": cuenta.pagos_desde.get(m.moneda)}
    )


def ajuste_dolares(
    lote: LotePorFuente,
    usuario: str,
    clave: str,
    cuenta: Cuenta,
    movimientos: Iterable[Movimiento],
) -> Movimiento | None:
    """Compensa los centavos con los que se cargan los movimientos en otra moneda."""
    extranjeros = [m for m in movimientos if m.moneda != cuenta.moneda]
    centavos = sum(1 if m.importe < 0 else -1 for m in extranjeros)
    if centavos == 0:
        return None
    fecha = lote.periodo.cierre_actual if lote.periodo else max(m.fecha for m in extranjeros)
    identidad = f"{AJUSTE}|{usuario}|{clave}|{fecha.isoformat()}"
    return Movimiento(
        usuario=usuario,
        cuenta=clave,
        fuente=lote.fuente,
        archivo=lote.archivo,
        fecha=fecha,
        fecha_original=fecha,
        descripcion="Ajuste consumos en dólar",
        importe=centavos * CENTAVO,
        moneda=cuenta.moneda,
        tipo="ingreso" if centavos > 0 else "gasto",
        external_id=hashlib.sha1(identidad.encode()).hexdigest(),
        flags=[AJUSTE],
    )
