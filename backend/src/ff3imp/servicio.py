"""Operaciones del importador. La CLI y la API solo llaman a estas funciones."""

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel

from ff3imp.bootstrap import Propuesta, proponer
from ff3imp.carga import ETIQUETA, transaccion
from ff3imp.categorizar import categorizar, validar_reglas
from ff3imp.config import Config, ErrorConfig, Usuario
from ff3imp.ff3 import CategoriaFF3, ClienteFF3, CuentaFF3, ErrorFF3, RechazoFF3
from ff3imp.lectores import leer_pdf
from ff3imp.modelo import Moneda, Movimiento
from ff3imp.plan import Fila, Plan, armar_plan, rango


class CuentaUsuario(BaseModel):
    clave: str
    nombre: str
    moneda: Moneda
    formatos: list[str]


class ErrorDeCarga(BaseModel):
    movimiento: Movimiento
    mensaje: str


class ResultadoCarga(BaseModel):
    etiqueta: str
    cargados: int
    errores: list[ErrorDeCarga]
    sin_intentar: int  # quedaron afuera porque la carga se cortó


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
    """Crea en Firefly los movimientos nuevos del plan.

    Si Firefly rechaza uno, sigue con los demás; ante cualquier otro error, corta. Volver a
    preparar el plan y cargar retoma lo que falta.
    """
    datos = config.usuarios[plan.usuario]
    ahora = datetime.now(ZoneInfo("America/Argentina/Buenos_Aires"))
    etiqueta = f"{ETIQUETA}-{ahora:%Y-%m-%d-%H%M%S}"
    # Se arman todos antes de enviar el primero, para no cortar a mitad por la configuración.
    cuerpos = [transaccion(m, datos, etiqueta) for m in plan.nuevos]
    cargados, errores = 0, []
    with _cliente(config, plan.usuario, transporte) as ff3:
        for m, cuerpo in zip(plan.nuevos, cuerpos, strict=True):
            try:
                ff3.crear(cuerpo)
                cargados += 1
            except RechazoFF3 as e:
                errores.append(ErrorDeCarga(movimiento=m, mensaje=str(e)))
            except ErrorFF3 as e:
                errores.append(ErrorDeCarga(movimiento=m, mensaje=str(e)))
                break
    return ResultadoCarga(
        etiqueta=etiqueta,
        cargados=cargados,
        errores=errores,
        sin_intentar=len(cuerpos) - cargados - len(errores),
    )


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
