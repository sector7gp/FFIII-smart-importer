"""Plan de carga: qué es nuevo, qué ya está en Firefly y qué se va a crear (PLAN.md §7 y §8)."""

import hashlib
import re
from collections.abc import Collection, Iterable
from datetime import date, timedelta
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Literal

from pydantic import BaseModel

from ff3imp.config import Cuenta, ErrorConfig, Usuario
from ff3imp.deteccion import contradice
from ff3imp.ff3 import TransaccionFF3
from ff3imp.modelo import ControlSaldo, LotePorFuente, Movimiento
from ff3imp.normalizar import SIN_TARJETA, controlar_saldo, normalizar
from ff3imp.transferencias import entre_cuentas_propias, otra_cuenta

# Una transferencia puede figurar con fechas distintas en cada cuenta.
TOLERANCIA = timedelta(days=4)
CENTAVO = Decimal("0.01")
AJUSTE = "ajuste_dolares"
POSIBLE_TRANSFERENCIA = "posible_transferencia"

_PAGO = re.compile(r"^(SU PAGO|PAGO DEL RESUMEN)\b", re.IGNORECASE)
# El Galicia muestra lo del fin de semana con esa fecha y, al pasar al día hábil, la cambia.
_CAMBIAN_LA_FECHA = {"galicia_xlsx"}
# Payoneer da los mismos movimientos en dos reportes, que pueden describirlos distinto.
_CAMBIAN_EL_TEXTO = {"payoneer_csv"}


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
    avisos: list[str] = []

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
        _como_transferencia(m, usuario) if _es_pago(m) or entre_cuentas_propias(m, usuario) else m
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
                    "Hay transferencias entre tus cuentas sin la otra cuenta: agregá una regla en"
                    " la configuración de tus cuentas, o cargá el archivo desde la web y elegila."
                )
            raise ErrorConfig(
                f"Falta indicar en la configuración de tus cuentas desde cuál se paga {plan.cuenta}"
                f" en {m.moneda} (pagos_desde)."
            )


def duplicados(
    movimientos: Collection[Movimiento],
    existentes: Collection[TransaccionFF3],
    ids_importados: Collection[str],
) -> tuple[set[str], set[str]]:
    """Movimientos que ya están en Firefly: los que cargó ff3imp, y los que coinciden con otros.

    Entre los primeros está el otro lado de una transferencia, que tiene el id de su extracto.
    """
    ids = {*ids_importados, *(t.external_id for t in existentes if t.external_id)}
    propios = {m.external_id for m in movimientos if m.external_id in ids}
    coinciden = _coincidentes(
        [m for m in movimientos if m.external_id not in ids],
        [t for t in existentes if t.external_id not in propios],
        ids_importados,
    )
    de_ff3imp = {id_ for id_, t in coinciden.items() if t.external_id in ids_importados}
    return propios | de_ff3imp, coinciden.keys() - de_ff3imp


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
) -> dict[str, TransaccionFF3]:
    """Movimientos que ya están en Firefly con otro id, o sin ninguno, y con cuál coinciden.

    Cada transacción de Firefly justifica un solo movimiento. Los de fecha exacta eligen primero,
    para que uno con tolerancia no les saque la suya.
    """
    if not movimientos:
        return {}
    inicio = min(m.fecha for m in movimientos)
    libres = list(existentes)
    encontrados: dict[str, TransaccionFF3] = {}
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
                elegida = max(candidatas, key=lambda t: _mismo_texto(m, t))
                libres.remove(elegida)
                encontrados[m.external_id] = elegida
        if margen == 0:
            _emparejar_sin_texto(movimientos, libres, encontrados)
    return encontrados


def _emparejar_sin_texto(
    movimientos: Collection[Movimiento],
    libres: list[TransaccionFF3],
    encontrados: dict[str, TransaccionFF3],
) -> None:
    """Une por fecha e importe lo que otro reporte de la misma fuente describe distinto.

    Sigue siendo uno a uno: si hay dos iguales y se cargó uno solo, el otro es nuevo. Para saber
    cuál, eligen primero los de texto más parecido.
    """
    pares = [
        (SequenceMatcher(None, m.descripcion.upper(), t.descripcion.upper()).ratio(), m, t)
        for m in movimientos
        if m.fuente in _CAMBIAN_EL_TEXTO and m.external_id not in encontrados
        for t in libres
        if t.fecha == m.fecha and t.importes.get(m.moneda) == m.importe
    ]
    for _, m, t in sorted(pares, key=lambda par: par[0], reverse=True):
        # Por identidad: dos transacciones distintas pueden tener los mismos datos.
        posicion = next((i for i, libre in enumerate(libres) if libre is t), None)
        if m.external_id not in encontrados and posicion is not None:
            encontrados[m.external_id] = libres.pop(posicion)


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


def _es_pago(m: Movimiento) -> bool:
    return m.tarjeta == SIN_TARJETA and m.importe > 0 and bool(_PAGO.match(m.descripcion))


def _como_transferencia(m: Movimiento, usuario: Usuario) -> Movimiento:
    if _es_pago(m):
        otra = usuario.cuentas[m.cuenta].pagos_desde.get(m.moneda)
    else:
        otra = otra_cuenta(m, usuario)
    return m.model_copy(update={"tipo": "transferencia", "contraparte": otra})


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
