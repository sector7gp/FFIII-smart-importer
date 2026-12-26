"""Plan de carga: qué es nuevo, qué ya está en Firefly y qué se va a crear (PLAN.md §7 y §8)."""

import hashlib
import re
from collections.abc import Collection, Iterable
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from ff3imp.config import Cuenta, ErrorConfig, Usuario
from ff3imp.deteccion import contradice, figura
from ff3imp.ff3 import TransaccionFF3
from ff3imp.modelo import ControlSaldo, LotePorFuente, Movimiento
from ff3imp.normalizar import SIN_TARJETA, controlar_saldo, normalizar

# Una transferencia puede figurar con fechas distintas en cada cuenta.
TOLERANCIA = timedelta(days=4)
CENTAVO = Decimal("0.01")
AJUSTE = "ajuste_dolares"
POSIBLE_TRANSFERENCIA = "posible_transferencia"

_PAGO = re.compile(r"^(SU PAGO|PAGO DEL RESUMEN)\b", re.IGNORECASE)
_CUENTAS_PROPIAS = re.compile(
    r"^(PAGO TARJETA|(RESCATE|SUSCRIPCION) FIMA|INGRESO DE DINERO|EXTRACCION"
    r"|TRANSF(ERENCIA|\.)? (DE )?(CTAS?|CUENTAS?) PROPIAS?|COMPRA BURSATIL|COMP\. TITULOS)\b",
    re.IGNORECASE,
)
# El Galicia muestra lo del fin de semana con esa fecha y, al pasar al día hábil, la cambia.
_CAMBIAN_LA_FECHA = {"galicia_xlsx"}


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
        raise ErrorConfig("El archivo no es de la cuenta elegida: no coincide tarjeta o moneda.")
    tarjeta = cuenta.tarjetas[0] if len(cuenta.tarjetas) == 1 else None
    movimientos = [
        _como_transferencia(m, cuenta) if _es_pago(m) or _entre_cuentas_propias(m, usuario) else m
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
            if m.tarjeta is None:
                raise ErrorConfig(
                    "Hay movimientos que parecen transferencias entre tus cuentas: cargá el"
                    " archivo desde la web, donde se puede indicar la otra cuenta."
                )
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
    return propios, _coincidentes(
        [m for m in movimientos if m.external_id not in ids],
        [t for t in existentes if t.external_id not in propios],
        ids_importados,
    )


def rango(lote: LotePorFuente) -> tuple[date, date]:
    """Fechas entre las que hay que buscar en Firefly los movimientos de un lote."""
    fechas = [m.fecha for m in lote.movimientos]
    if lote.periodo:
        # Las cuotas de compras viejas se cargan con una fecha del período.
        fechas = [f for f in fechas if f >= lote.periodo.cierre_anterior - timedelta(days=31)]
        fechas += [lote.periodo.cierre_anterior, lote.periodo.cierre_actual]
    margen = TOLERANCIA + timedelta(days=3)
    return min(fechas) - margen, max(fechas) + margen


def _coincidentes(
    movimientos: Collection[Movimiento],
    existentes: Collection[TransaccionFF3],
    ids_importados: Collection[str],
) -> set[str]:
    """Movimientos que ya están en Firefly con otro id, o sin ninguno.

    Cada transacción de Firefly justifica un solo movimiento. Los de fecha exacta eligen primero,
    para que uno con tolerancia no les saque la suya.
    """
    if not movimientos:
        return set()
    inicio = min(m.fecha for m in movimientos)
    libres = list(existentes)
    encontrados = set()
    for margen in range(TOLERANCIA.days + 1):
        for m in movimientos:
            if m.external_id in encontrados:
                continue
            candidatas = [
                t
                for t in libres
                if abs((t.fecha - m.fecha).days) == margen
                and t.importes.get(m.moneda) == m.importe
                and _es_el_mismo(m, t, inicio, t.external_id in ids_importados)
            ]
            if candidatas:
                libres.remove(max(candidatas, key=lambda t: _mismo_texto(m, t)))
                encontrados.add(m.external_id)
    return encontrados


def _es_el_mismo(m: Movimiento, t: TransaccionFF3, inicio: date, importada: bool) -> bool:
    """`t` tiene el mismo importe y una fecha cercana. `importada`: la cargó ff3imp."""
    if t.fecha == m.fecha and not importada:
        return True
    if _mismo_texto(m, t):
        if m.fuente in _CAMBIAN_LA_FECHA and t.fecha <= m.fecha:
            # Antes de `inicio` puede ser otro igual, de un extracto anterior; salvo en fin de
            # semana, que es una fecha provisoria.
            return t.fecha >= inicio or t.fecha.weekday() >= 5
        return not importada and t.fecha >= inicio and _es_transferencia(m)
    # El otro lado de una transferencia tiene otro texto y puede tener otra fecha.
    return _es_transferencia(m) and (t.es_transferencia or not importada)


def _mismo_texto(m: Movimiento, t: TransaccionFF3) -> bool:
    """Sin importar el orden: el Galicia cambia algunos detalles de lugar."""
    return sorted(m.descripcion.upper().split()) == sorted(t.descripcion.upper().split())


def _es_transferencia(m: Movimiento) -> bool:
    return m.tipo == "transferencia" or POSIBLE_TRANSFERENCIA in m.flags or _es_pago(m)


def _entre_cuentas_propias(m: Movimiento, usuario: Usuario) -> bool:
    """En un extracto de cuenta: por el concepto, o porque nombra un dato de otra cuenta propia."""
    if m.tarjeta is not None:
        return False
    propios = [i for c in usuario.cuentas.values() for i in c.identificadores]
    return bool(_CUENTAS_PROPIAS.match(m.descripcion)) or any(
        figura(i, m.descripcion) for i in propios
    )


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
