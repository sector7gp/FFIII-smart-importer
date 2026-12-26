"""Operaciones del importador. La CLI y la API solo llaman a estas funciones."""

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel

from ff3imp.bootstrap import Propuesta, proponer
from ff3imp.carga import ETIQUETA, etiqueta_de, transaccion
from ff3imp.categorizar import categorizar, validar_reglas
from ff3imp.config import Config, ErrorConfig, Usuario
from ff3imp.ff3 import CategoriaFF3, ClienteFF3, CuentaFF3, ErrorFF3, NoExisteFF3, RechazoFF3
from ff3imp.lectores import leer_pdf
from ff3imp.modelo import Moneda, Movimiento
from ff3imp.plan import Fila, Plan, armar_plan, rango
from ff3imp.registro import Lote, Registro


class CuentaUsuario(BaseModel):
    clave: str
    nombre: str
    moneda: Moneda
    formatos: list[str]


class ErrorDeCarga(BaseModel):
    movimiento: Movimiento
    mensaje: str


class ResultadoCarga(BaseModel):
    lote: str | None  # None si no había nada para cargar
    cargados: int
    errores: list[ErrorDeCarga]
    sin_intentar: int  # quedaron afuera porque la carga se cortó


class PlanRollback(BaseModel):
    lote: Lote
    a_borrar: list[str]  # ids de Firefly registrados que tienen el tag del lote
    sin_registrar: list[str]  # tienen el tag pero no están en el registro: no se tocan


class ResultadoRollback(BaseModel):
    borradas: int
    no_estaban: int
    sin_tag: list[str]  # no se borraron porque ya no tienen el tag del lote
    error: str | None  # se cortó antes de terminar
    revertido: bool


def _cliente(config: Config, usuario: str, transporte: httpx.BaseTransport | None) -> ClienteFF3:
    return ClienteFF3(config.ff3_url, config.token(usuario), transporte=transporte)


def listar_cuentas(
    config: Config, usuario: str, *, transporte: httpx.BaseTransport | None = None
) -> list[CuentaFF3]:
    with _cliente(config, usuario, transporte) as ff3:
        return ff3.cuentas()


def cuentas_de_usuario(
    config: Config, usuario: str, *, transporte: httpx.BaseTransport | None = None
) -> list[CuentaUsuario]:
    """Las cuentas de cuentas.yaml, con el nombre que tienen en Firefly."""
    nombres = {c.id: c.nombre for c in listar_cuentas(config, usuario, transporte=transporte)}
    return [
        CuentaUsuario(
            clave=clave,
            nombre=nombres.get(c.ff3_id or "", clave),
            moneda=c.moneda,
            formatos=c.formato,
        )
        for clave, c in config.usuarios[usuario].cuentas.items()
    ]


def listar_categorias(
    config: Config, usuario: str, *, transporte: httpx.BaseTransport | None = None
) -> list[CategoriaFF3]:
    with _cliente(config, usuario, transporte) as ff3:
        return ff3.categorias()


def proponer_reglas(
    config: Config,
    usuario: str,
    desde: date,
    hasta: date,
    *,
    minimo: int = 2,
    transporte: httpx.BaseTransport | None = None,
) -> Propuesta:
    """Propone reglas a partir de lo ya categorizado en Firefly. No escribe nada."""
    with _cliente(config, usuario, transporte) as ff3:
        historial = ff3.categorizadas(desde, hasta)
    return proponer(historial, config.reglas.get(usuario, []), minimo)


def preparar_plan(
    config: Config,
    usuario: str,
    archivo: Path,
    *,
    cuenta: str | None = None,
    anio: int | None = None,
    transporte: httpx.BaseTransport | None = None,
) -> Plan:
    """Lee el archivo y lo compara con Firefly. No escribe nada."""
    with _cliente(config, usuario, transporte) as ff3:
        datos = config.usuarios[usuario]
        lote = leer_pdf(archivo, anio)
        clave = _elegir_cuenta(datos, lote.fuente, cuenta)
        ff3_id = datos.cuentas[clave].ff3_id
        if ff3_id is None:
            raise ErrorConfig(f"Falta el ff3_id de {clave} en cuentas.yaml.")
        reglas = config.reglas.get(usuario, [])
        if reglas:
            validar_reglas(reglas, {c.nombre for c in ff3.categorias()})
        plan = armar_plan(
            lote,
            usuario,
            clave,
            datos,
            existentes=ff3.transacciones(ff3_id, *rango(lote)),
            ids_importados=ff3.external_ids(ETIQUETA),
        )
    filas = [
        Fila(movimiento=categorizar(f.movimiento, reglas), estado=f.estado) for f in plan.filas
    ]
    return plan.model_copy(update={"filas": filas})


def cargar(
    config: Config, plan: Plan, *, transporte: httpx.BaseTransport | None = None
) -> ResultadoCarga:
    """Crea en Firefly los movimientos nuevos del plan, como un lote que se puede revertir.

    Si Firefly rechaza uno, sigue con los demás; ante cualquier otro error, corta. Volver a
    preparar el plan y cargar retoma lo que falta, en otro lote.
    """
    nuevos = plan.nuevos
    if not nuevos:
        return ResultadoCarga(lote=None, cargados=0, errores=[], sin_intentar=0)
    datos = config.usuarios[plan.usuario]
    # Se arman antes de abrir el lote, para que un error de configuración no deje uno vacío.
    for m in nuevos:
        transaccion(m, datos, "")
    registro = _registro(config)
    lote = registro.abrir_lote(plan.usuario, plan.cuenta, nuevos[0].archivo, _ahora())
    cargados, errores = 0, []
    with _cliente(config, plan.usuario, transporte) as ff3:
        for m in nuevos:
            try:
                ff3_id = ff3.crear(transaccion(m, datos, lote))
            except RechazoFF3 as e:
                errores.append(ErrorDeCarga(movimiento=m, mensaje=str(e)))
                continue
            except ErrorFF3 as e:
                errores.append(ErrorDeCarga(movimiento=m, mensaje=str(e)))
                break
            cargados += 1
            # Se registra de a uno: si el proceso se corta, lo creado ya quedó anotado.
            registro.agregar(lote, ff3_id, m.external_id)
    return ResultadoCarga(
        lote=lote,
        cargados=cargados,
        errores=errores,
        sin_intentar=len(nuevos) - cargados - len(errores),
    )


def preparar_rollback(
    config: Config,
    usuario: str,
    lote_id: str,
    *,
    transporte: httpx.BaseTransport | None = None,
) -> PlanRollback:
    """Qué borraría un rollback. Solo lee."""
    config.token(usuario)  # valida el usuario
    lote = _registro(config).lote(lote_id, usuario)
    if lote is None:
        raise ErrorConfig(f"{usuario} no tiene ningún lote '{lote_id}'.")
    with _cliente(config, usuario, transporte) as ff3:
        en_firefly = ff3.ids_con_etiqueta(etiqueta_de(lote_id))
    return PlanRollback(
        lote=lote,
        a_borrar=[i for i in lote.pendientes if i in en_firefly],
        sin_registrar=sorted(en_firefly - set(lote.pendientes)),
    )


def revertir(
    config: Config, plan: PlanRollback, *, transporte: httpx.BaseTransport | None = None
) -> ResultadoRollback:
    """Borra de Firefly las transacciones registradas del lote que todavía tengan su tag.

    Ante un error corta; repetirlo retoma lo que falta. El lote queda revertido solo cuando no
    queda en Firefly ninguna de sus transacciones registradas.
    """
    lote, registro = plan.lote, _registro(config)
    borradas, no_estaban, sin_tag, error = 0, 0, [], None
    with _cliente(config, lote.usuario, transporte) as ff3:
        for ff3_id in lote.pendientes:
            try:
                if not ff3.tiene_etiqueta(ff3_id, etiqueta_de(lote.id)):
                    sin_tag.append(ff3_id)
                    continue
                ff3.borrar(ff3_id)
                borradas += 1
            except NoExisteFF3:
                no_estaban += 1  # la borraron a mano, o en un intento anterior que se cortó
            except ErrorFF3 as e:
                error = str(e)
                break
            registro.marcar_borrada(lote.id, ff3_id)
    revertido = error is None and not sin_tag
    if revertido and lote.revertido is None:
        registro.marcar_revertido(lote.id, _ahora())
    return ResultadoRollback(
        borradas=borradas,
        no_estaban=no_estaban,
        sin_tag=sin_tag,
        error=error,
        revertido=revertido,
    )


def _registro(config: Config) -> Registro:
    return Registro(config.datos / "ff3imp.sqlite")


def _ahora() -> datetime:
    return datetime.now(ZoneInfo("America/Argentina/Buenos_Aires"))


def _elegir_cuenta(usuario: Usuario, formato: str, pedida: str | None) -> str:
    posibles = [clave for clave, c in usuario.cuentas.items() if formato in c.formato]
    if pedida is not None:
        if pedida not in posibles:
            raise ErrorConfig(f"La cuenta '{pedida}' no existe o no acepta el formato {formato}.")
        return pedida
    if len(posibles) != 1:
        cuales = ", ".join(posibles) or "ninguna"
        raise ErrorConfig(f"Elegí la cuenta con --cuenta. Aceptan {formato}: {cuales}.")
    return posibles[0]
