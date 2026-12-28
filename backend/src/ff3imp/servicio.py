"""Operaciones del importador. La CLI y la API solo llaman a estas funciones."""

import hashlib
import logging
import secrets
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Lock
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel

from ff3imp import lectores
from ff3imp.bd import ErrorRegistro
from ff3imp.bootstrap import Propuesta, comercio, por_comercio, proponer
from ff3imp.cache import CacheCategorias, Recordada
from ff3imp.carga import ETIQUETA, etiqueta_de, transaccion
from ff3imp.categorizar import SIN_CATEGORIA, categorizar, validar_reglas
from ff3imp.clasificador_llm import Clasificador, ErrorClasificador
from ff3imp.config import Config, ErrorConfig, Usuario
from ff3imp.deteccion import AsignadaPor, compatibles, contradice, detectar
from ff3imp.ff3 import (
    CategoriaFF3,
    ClienteFF3,
    CuentaFF3,
    ErrorFF3,
    NoExisteFF3,
    RechazoFF3,
    TransaccionFF3,
)
from ff3imp.lectores import ErrorLectura, FormatoDesconocido, leer_archivo
from ff3imp.lectores.base import FaltaPdftotext
from ff3imp.modelo import LotePorFuente, Moneda, Movimiento
from ff3imp.normalizar import ErrorSaldo, controlar_saldo
from ff3imp.plan import (
    AJUSTE,
    POSIBLE_TRANSFERENCIA,
    Plan,
    armar_plan,
    rango,
    verificar_contrapartes,
)
from ff3imp.registro import Lote, Registro
from ff3imp.revision import (
    DatosInvalidos,
    con_ajuste,
    corregir,
    filas_de,
    recontrolar,
)
from ff3imp.subidas import (
    ControlSubida,
    ErrorMovimiento,
    EstadoInvalido,
    FilaSubida,
    MotivoRechazo,
    PeriodoSubida,
    Resultado,
    Resumen,
    Subida,
    SubidaNoExiste,
    Subidas,
)

_log = logging.getLogger(__name__)
# Una carga por vez: si el mismo archivo se subió dos veces, la segunda ve lo que creó la primera.
_CARGA = Lock()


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


class CuentaNoCoincide(Exception):
    def __init__(self, cuenta: str) -> None:
        self.cuenta = cuenta
        super().__init__("El archivo no corresponde a la cuenta elegida.")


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
    """Las cuentas configuradas, con el nombre que tienen en Firefly."""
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
    """Propone reglas a partir de lo ya categorizado en Firefly, y recuerda cada comercio.

    No escribe nada en Firefly.
    """
    with _cliente(config, usuario, transporte) as ff3:
        historial = ff3.categorizadas(desde, hasta)
    recordadas = {
        nombre: Recordada(categoria=categoria, origen="bootstrap")
        for nombre, categoria in por_comercio(historial).items()
    }
    _cache(config).guardar(usuario, recordadas, ahora())
    return proponer(historial, config.reglas.get(usuario, []), minimo)


def preparar_plan(
    config: Config,
    usuario: str,
    archivo: Path,
    *,
    cuenta: str | None = None,
    anio: int | None = None,
    recategorizar: bool = False,
    transporte: httpx.BaseTransport | None = None,
) -> Plan:
    """Lee el archivo y lo compara con Firefly. No escribe nada en Firefly.

    `recategorizar`: vuelve a consultar a Haiku lo que antes no pudo resolver.
    """
    with _cliente(config, usuario, transporte) as ff3:
        datos = config.usuarios[usuario]
        lote = leer_archivo(archivo, anio)
        clave = _elegir_cuenta(datos, lote, cuenta)
        plan = _comparar(config, usuario, clave, lote, ff3, recategorizar)
    if lote.es_tarjeta:  # en una cuenta, el plan sirve para ver cuáles son
        verificar_contrapartes(plan)
    return plan


def _comparar(
    config: Config,
    usuario: str,
    clave: str,
    lote: LotePorFuente,
    ff3: ClienteFF3,
    recategorizar: bool = False,
) -> Plan:
    """El plan de un lote ya leído: qué está en Firefly y con qué categoría iría lo demás."""
    categorias = [c.nombre for c in ff3.categorias()]
    validar_reglas(config.reglas.get(usuario, []), categorias)
    existentes, ids = _en_firefly(config, usuario, clave, lote, ff3)
    plan = armar_plan(lote, usuario, clave, config.usuarios[usuario], existentes, ids)
    if movidas := _movidas(config, usuario, plan.nuevos, ff3):
        ids |= movidas
        plan = armar_plan(lote, usuario, clave, config.usuarios[usuario], existentes, ids)
    return _con_categorias(config, usuario, plan, categorias, recategorizar)


def _con_categorias(
    config: Config, usuario: str, plan: Plan, categorias: list[str], recategorizar: bool
) -> Plan:
    reglas = config.reglas.get(usuario, [])
    cache = _cache(config).todas(usuario)
    # Una categoría recordada que después se borró de Firefly no se usa.
    recordadas = {k: r.aplicable for k, r in cache.items() if r.aplicable in categorias}

    # Lo que ya está en Firefly no se consulta: no se va a cargar.
    por_preguntar: dict[str, Decimal] = {}
    for m in plan.nuevos:
        nombre = comercio(m.descripcion)
        if not nombre or SIN_CATEGORIA not in categorizar(m, reglas, recordadas)[0].flags:
            continue
        previa = cache.get(nombre)
        borrada = previa and previa.categoria and previa.categoria not in categorias
        if previa is None or (previa.origen == "haiku" and (recategorizar or borrada)):
            por_preguntar.setdefault(nombre, m.importe)

    # Sus propias respuestas no sirven de ejemplo: repetiría sus errores.
    ejemplos = {k: c for k, c in recordadas.items() if cache[k].origen != "haiku"}
    de_haiku, avisos = _preguntar(config, usuario, por_preguntar, categorias, ejemplos)
    filas = []
    for f in plan.filas:
        m, origen = categorizar(f.movimiento, reglas, recordadas, de_haiku)
        filas.append(f.model_copy(update={"movimiento": m, "categoria_origen": origen}))
    return plan.model_copy(update={"filas": filas, "avisos": avisos})


def _preguntar(
    config: Config,
    usuario: str,
    comercios: dict[str, Decimal],
    categorias: list[str],
    ejemplos: dict[str, str],
) -> tuple[dict[str, str], list[str]]:
    """Las categorías que Haiku da por seguras, y los avisos. Si falla, se sigue sin ellas."""
    if not comercios or not categorias or config.clave_anthropic is None:
        return {}, []
    try:
        respuestas = _clasificador(config).clasificar(comercios, categorias, ejemplos)
    except ErrorClasificador as e:
        aviso = f"No se consultó a Haiku: {e}. Lo que falta queda sin categoría."
        _log.warning(aviso)
        return {}, [aviso]
    nuevas = {
        nombre: Recordada(categoria=r.categoria, origen="haiku", confianza=r.confianza)
        for nombre, r in respuestas.items()
    }
    _cache(config).guardar(usuario, nuevas, ahora())
    return {nombre: c for nombre, r in nuevas.items() if (c := r.aplicable)}, []


def _clasificador(config: Config) -> Clasificador:
    assert config.clave_anthropic is not None
    return Clasificador(config.clave_anthropic, config.modelo_categorias)


def _en_firefly(
    config: Config, usuario: str, clave: str, lote: LotePorFuente, ff3: ClienteFF3
) -> tuple[list[TransaccionFF3], set[str]]:
    """Lo que tiene la cuenta en las fechas del lote, y los ids de lo que cargó ff3imp ahí."""
    ff3_id = config.usuarios[usuario].cuentas[clave].ff3_id
    if ff3_id is None:
        raise ErrorConfig(f"A la cuenta {clave} le falta su cuenta de Firefly (ff3_id).")
    existentes = ff3.transacciones(ff3_id, *rango(lote))
    return existentes, {
        t.external_id for t in existentes if t.external_id and ETIQUETA in t.etiquetas
    }


def _movidas(
    config: Config, usuario: str, nuevos: Iterable[Movimiento], ff3: ClienteFF3
) -> set[str]:
    """De los que parecen nuevos, los que siguen en Firefly con otra fecha o en otra cuenta."""
    vigentes = _registro(config).vigentes(usuario)
    movidas = set()
    for m in nuevos:
        if m.external_id not in vigentes:
            continue
        try:
            if ff3.tiene_etiqueta(vigentes[m.external_id], ETIQUETA):
                movidas.add(m.external_id)
        except NoExisteFF3:
            pass  # la borraron en Firefly: se puede volver a cargar
    return movidas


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
    verificar_contrapartes(plan)
    datos = config.usuarios[plan.usuario]
    # Se arman antes de abrir el lote, para que un error de configuración no deje uno vacío.
    for m in nuevos:
        transaccion(m, datos, "")
    registro = _registro(config)
    lote = registro.abrir_lote(plan.usuario, plan.cuenta, nuevos[0].archivo, ahora())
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
    subida = _subidas(config).del_lote(lote_id)
    if subida and ver_subida(config, usuario, subida).estado == "cargando":
        raise ErrorConfig("Hay una carga en curso de esa subida: esperá a que termine.")
    with _cliente(config, usuario, transporte) as ff3:
        en_firefly = ff3.ids_con_etiqueta(
            etiqueta_de(lote_id), creadas_desde=lote.creado.date() - timedelta(days=1)
        )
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
            # Primero la subida: si se corta acá, al repetirlo se vuelve a pasar por las dos.
            _desmarcar(config, lote, ff3_id)
            registro.marcar_borrada(lote.id, ff3_id)
    revertido = error is None and not sin_tag
    if revertido and lote.revertido is None:
        registro.marcar_revertido(lote.id, ahora())
    return ResultadoRollback(
        borradas=borradas,
        no_estaban=no_estaban,
        sin_tag=sin_tag,
        error=error,
        revertido=revertido,
    )


def subir_archivo(config: Config, usuario: str, nombre: str, contenido: bytes) -> Subida:
    """Guarda el archivo, detecta de qué cuenta es y lo agrega al historial. No usa Firefly."""
    id_ = f"s_{secrets.token_hex(8)}"
    # Algunos navegadores mandan la ruta entera.
    nombre = nombre.replace("\\", "/").rsplit("/", 1)[-1][-200:] or "archivo"
    ruta = _archivo(config, id_)
    # Son extractos: que solo los lea el usuario del sistema que corre el importador.
    ruta.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    ruta.write_bytes(contenido)
    subida = Subida(
        id=id_, archivo=nombre, creada=ahora().replace(microsecond=0), estado="detectando"
    )
    try:
        subida, lote = _detectar(config, usuario, subida, ruta)
        _subidas(config).agregar(usuario, hashlib.sha256(contenido).hexdigest(), subida, lote)
    except BaseException:
        ruta.unlink(missing_ok=True)
        raise
    return ver_subida(config, usuario, id_)


def historial(config: Config, usuario: str) -> list[Subida]:
    return _subidas(config).lista(usuario)


def ver_subida(config: Config, usuario: str, id_: str) -> Subida:
    subida = _subidas(config).una(usuario, id_)
    if subida is None:
        raise SubidaNoExiste
    return subida


def descartar_subida(config: Config, usuario: str, id_: str) -> None:
    subida = ver_subida(config, usuario, id_)
    ya_cargo = subida.resultado is not None and subida.resultado.cargados > 0
    if subida.estado in ("cargando", "cargado") or ya_cargo:
        raise EstadoInvalido(subida.estado)
    if not _subidas(config).borrar(usuario, id_, desde=subida.estado):
        raise EstadoInvalido(ver_subida(config, usuario, id_).estado)
    _archivo(config, id_).unlink(missing_ok=True)


def asignar_cuenta(config: Config, usuario: str, id_: str, cuenta: str) -> Subida:
    """Asigna la cuenta, o la cambia si todavía no se cargó nada. Cambiarla descarta el plan."""
    repo, datos = _subidas(config), config.usuarios[usuario]
    lote = repo.lote(usuario, id_)
    with repo.edicion(usuario, id_) as e:
        ya_cargo = any(f.cargado for f in e.filas or [])
        if e.subida.estado not in ("requiere_cuenta", "listo_para_revisar") or ya_cargo:
            raise EstadoInvalido(e.subida.estado)
        if cuenta not in e.subida.cuentas_posibles or cuenta not in datos.cuentas:
            raise DatosInvalidos("cuenta", "Elegí una de las cuentas posibles.")
        assert lote is not None  # se guarda siempre que el archivo se pudo leer
        if contradice(lote, datos.cuentas[cuenta]):
            raise CuentaNoCoincide(cuenta)
        if cuenta == e.subida.cuenta:
            e.subida = e.subida.model_copy(update={"cuenta_asignada_por": "usuario"})
        else:
            subida = _con_cuenta(e.subida, lote, cuenta, "usuario", compatibles(lote, datos))
            e.subida = subida.model_copy(update={"resumen": None, "resultado": None})
            e.filas = None
    return ver_subida(config, usuario, id_)


def ver_plan(
    config: Config,
    usuario: str,
    id_: str,
    *,
    transporte: httpx.BaseTransport | None = None,
) -> tuple[Subida, list[FilaSubida]]:
    """El plan de una subida: la primera vez compara con Firefly; después, usa el guardado."""
    repo = _subidas(config)
    subida = ver_subida(config, usuario, id_)
    if subida.estado not in ("listo_para_revisar", "cargando", "cargado"):
        raise EstadoInvalido(subida.estado)
    if (filas := repo.filas(usuario, id_)) is not None:
        return subida, filas
    lote, clave = repo.lote(usuario, id_), subida.cuenta
    assert lote is not None and clave is not None
    with _cliente(config, usuario, transporte) as ff3:
        filas = filas_de(_comparar(config, usuario, clave, lote, ff3))
    with repo.edicion(usuario, id_) as e:
        # Mientras tanto, otro pedido pudo guardar el plan o cambiar la cuenta.
        if e.filas is None and e.subida.cuenta == clave:
            e.filas = filas
    return ver_plan(config, usuario, id_, transporte=transporte)


def corregir_movimiento(
    config: Config,
    usuario: str,
    id_: str,
    movimiento_id: str,
    cambios: dict[str, Any],
    *,
    transporte: httpx.BaseTransport | None = None,
) -> tuple[FilaSubida, Resumen]:
    """Cambia un movimiento del plan. Una categoría elegida se recuerda para ese comercio."""
    repo, datos = _subidas(config), config.usuarios[usuario]
    lote = repo.lote(usuario, id_)
    categoria = cambios.get("categoria")

    def aplicar(filas: list[FilaSubida], i: int, clave: str) -> list[FilaSubida]:
        assert lote is not None
        filas = [*filas]
        filas[i] = corregir(filas[i], cambios, clave, datos.cuentas)
        return con_ajuste(filas, lote, usuario, clave, datos.cuentas[clave])

    # Dos vueltas: la primera descarta lo inválido antes de preguntarle a Firefly.
    for guardar in (False, True):
        with repo.edicion(usuario, id_) as e:
            if e.subida.estado != "listo_para_revisar":
                raise EstadoInvalido(e.subida.estado)
            i = e.fila(movimiento_id)
            assert e.filas is not None and e.subida.cuenta is not None
            filas = aplicar(e.filas, i, e.subida.cuenta)
            if guardar:
                e.filas = filas
        if not guardar and categoria is not None:
            with _cliente(config, usuario, transporte) as ff3:
                if categoria not in {c.nombre for c in ff3.categorias()}:
                    raise DatosInvalidos(
                        "categoria",
                        f"No existe la categoría «{categoria}».",
                        "La categoría no existe en Firefly.",
                    )
    if categoria is not None:
        _cache(config).confirmar(usuario, filas[i].movimiento.descripcion, categoria, ahora())
    resumen = ver_subida(config, usuario, id_).resumen
    assert resumen is not None
    return filas[i], resumen


def iniciar_carga(config: Config, usuario: str, id_: str) -> Subida:
    """Pasa la subida a `cargando`. Después hay que llamar a `ejecutar_carga`."""
    with _subidas(config).edicion(usuario, id_) as e:
        if e.subida.estado != "listo_para_revisar" or e.filas is None:
            raise EstadoInvalido(e.subida.estado)
        e.subida = e.subida.model_copy(update={"estado": "cargando"})
    return ver_subida(config, usuario, id_)


def ejecutar_carga(
    config: Config,
    usuario: str,
    id_: str,
    *,
    transporte: httpx.BaseTransport | None = None,
) -> None:
    """Carga lo pendiente de una subida en `cargando`. No lanza: deja el error en el resultado."""
    errores: list[ErrorMovimiento] = []
    general = None
    with _CARGA:
        try:
            _cargar_pendientes(config, usuario, id_, errores, transporte)
        except (ErrorConfig, ErrorFF3, ErrorRegistro) as e:
            general = str(e)
        except Exception as e:
            # Solo el tipo: el mensaje podría tener datos del extracto.
            _log.error("Error inesperado en una carga: %s", type(e).__name__)
            general = "Ocurrió un error inesperado."
        _terminar_carga(config, usuario, id_, errores, general)


def recuperar_cargas(config: Config) -> None:
    """Al arrancar: una carga que quedó a medias porque se cerró el servidor se puede reintentar."""
    if ruta_base(config).exists():
        for usuario, id_ in _subidas(config).cargando():
            mensaje = "La carga se interrumpió porque se reinició el servidor."
            _terminar_carga(config, usuario, id_, [], mensaje)


def _cargar_pendientes(
    config: Config,
    usuario: str,
    id_: str,
    errores: list[ErrorMovimiento],
    transporte: httpx.BaseTransport | None,
) -> None:
    repo, registro, datos = _subidas(config), _registro(config), config.usuarios[usuario]
    subida, lote = ver_subida(config, usuario, id_), repo.lote(usuario, id_)
    clave = subida.cuenta
    assert lote is not None and clave is not None
    with _cliente(config, usuario, transporte) as ff3:
        existentes, ids = _en_firefly(config, usuario, clave, lote, ff3)
        pendientes = [f.movimiento for f in repo.filas(usuario, id_) or [] if f.pendiente]
        ids |= _movidas(config, usuario, pendientes, ff3)
        with repo.edicion(usuario, id_) as e:
            filas = recontrolar(e.filas or [], existentes, ids)
            e.filas = filas = con_ajuste(filas, lote, usuario, clave, datos.cuentas[clave])

        lote_id = None
        for f in (f for f in filas if f.pendiente):
            m = f.movimiento
            if POSIBLE_TRANSFERENCIA in m.flags:
                mensaje = "Falta indicar desde qué cuenta se pagó, o que no es una transferencia."
                errores.append(ErrorMovimiento(movimiento_id=f.id, mensaje=mensaje))
                continue
            if AJUSTE in m.flags and errores:
                break  # va al final: depende de lo que se termine cargando
            try:
                transaccion(m, datos, "")  # un error de configuración no abre un lote
                if lote_id is None:
                    lote_id = registro.abrir_lote(usuario, clave, subida.archivo, ahora())
                    repo.vincular(id_, lote_id)
                ff3_id = ff3.crear(transaccion(m, datos, lote_id))
            except (RechazoFF3, ErrorConfig) as err:
                errores.append(ErrorMovimiento(movimiento_id=f.id, mensaje=str(err)))
                continue
            except ErrorFF3 as err:
                errores.append(ErrorMovimiento(movimiento_id=f.id, mensaje=str(err)))
                break
            registro.agregar(lote_id, ff3_id, m.external_id)
            with repo.edicion(usuario, id_) as e:
                assert e.filas is not None
                i = e.fila(f.id)
                e.filas[i] = e.filas[i].model_copy(update={"ff3_id": ff3_id})


def _terminar_carga(
    config: Config,
    usuario: str,
    id_: str,
    errores: list[ErrorMovimiento],
    general: str | None,
) -> None:
    with _subidas(config).edicion(usuario, id_) as e:
        filas = e.filas or []
        pendientes = [f for f in filas if f.pendiente]
        if general and filas:
            # El contrato no tiene errores generales: va en el primero que falta.
            id_error = (pendientes or filas)[0].id
            errores = [*errores, ErrorMovimiento(movimiento_id=id_error, mensaje=general)]
        completa = not pendientes and not errores
        e.subida = e.subida.model_copy(
            update={
                "estado": "cargado" if completa else "listo_para_revisar",
                # `cargados` y `salteados` los completa la edición al guardar.
                "resultado": Resultado(
                    finalizado=ahora().replace(microsecond=0),
                    cargados=0,
                    salteados=0,
                    errores=errores,
                ),
            }
        )


def _desmarcar(config: Config, lote: Lote, ff3_id: str) -> None:
    """Una transacción que se borró de Firefly vuelve a estar pendiente en su subida."""
    repo = _subidas(config)
    id_ = repo.del_lote(lote.id)
    if id_ is None:
        return
    with repo.edicion(lote.usuario, id_) as e:
        e.filas = [
            f.model_copy(update={"ff3_id": None}) if f.ff3_id == ff3_id else f
            for f in e.filas or []
        ]
        if e.subida.estado == "cargado":
            e.subida = e.subida.model_copy(update={"estado": "listo_para_revisar"})


def _detectar(
    config: Config, usuario: str, subida: Subida, ruta: Path
) -> tuple[Subida, LotePorFuente | None]:
    formato = None
    try:
        abierto = lectores.abrir(ruta)
        formato = abierto.formato
        lote = abierto.leer(subida.archivo)
    except FaltaPdftotext:
        raise
    except FormatoDesconocido as e:
        return _rechazada(subida, "formato_desconocido", str(e)), None
    except ErrorLectura as e:
        return _rechazada(subida, "archivo_ilegible", str(e), formato=formato), None
    except (ValueError, ArithmeticError):
        mensaje = "El archivo tiene datos que no se pudieron interpretar."
        return _rechazada(subida, "archivo_ilegible", mensaje, formato=formato), None

    d = detectar(lote, abierto.identidad, usuario, config.usuarios)
    subida = subida.model_copy(update={"formato": formato})
    if d.ajena:
        # Sin el lote: de un archivo ajeno no se guarda lo leído.
        mensaje = f"Este archivo es de la cuenta {d.ajena} del otro usuario."
        return _rechazada(subida, "cuenta_de_otro_usuario", mensaje), None
    if d.cuenta:
        opciones = compatibles(lote, config.usuarios[usuario])
        return _con_cuenta(subida, lote, d.cuenta, d.por, opciones), lote
    if d.posibles:
        cambios = {"estado": "requiere_cuenta", "cuentas_posibles": d.posibles}
        return subida.model_copy(update=cambios), lote
    acepta = any(formato in c.formato for c in config.usuarios[usuario].cuentas.values())
    mensaje = (
        "La tarjeta del resumen no está en ninguna de tus cuentas."
        if acepta and lote.es_tarjeta
        else "No tenés ninguna cuenta en esa moneda para este formato."
        if acepta
        else f"No tenés ninguna cuenta que acepte el formato {formato}."
    )
    return _rechazada(subida, "sin_cuenta_para_formato", mensaje), None


def _con_cuenta(
    subida: Subida,
    lote: LotePorFuente,
    cuenta: str,
    por: AsignadaPor | None,
    opciones: list[str],
) -> Subida:
    """La subida ya leída: lista para revisar, o rechazada si el saldo no cierra.

    `opciones`: las cuentas compatibles. Si hay más de una, se puede cambiar.
    """
    controles = controlar_saldo(lote)
    if lote.periodo:
        desde = lote.periodo.cierre_anterior + timedelta(days=1)
        periodo = PeriodoSubida(desde=desde, hasta=lote.periodo.cierre_actual)
    else:
        fechas = [m.fecha for m in lote.movimientos]
        periodo = PeriodoSubida(desde=min(fechas), hasta=max(fechas)) if fechas else None
    subida = subida.model_copy(
        update={
            "estado": "listo_para_revisar",
            "cuenta": cuenta,
            "cuenta_asignada_por": por,
            "cuentas_posibles": opciones if len(opciones) > 1 else [],
            "periodo": periodo,
            "control_saldo": [
                ControlSubida(**c.model_dump(), diferencia=c.diferencia, cierra=c.cierra)
                for c in controles
            ]
            or None,
        }
    )
    if all(c.cierra for c in controles):
        return subida
    return _rechazada(subida, "saldo_no_cierra", str(ErrorSaldo(controles)))


def _rechazada(subida: Subida, codigo: str, mensaje: str, **cambios: str | None) -> Subida:
    motivo = MotivoRechazo(codigo=codigo, mensaje=mensaje)
    return subida.model_copy(update={"estado": "rechazado", "motivo_rechazo": motivo, **cambios})


def _subidas(config: Config) -> Subidas:
    return Subidas(ruta_base(config))


def _cache(config: Config) -> CacheCategorias:
    return CacheCategorias(ruta_base(config))


def ruta_base(config: Config) -> Path:
    return config.datos / "ff3imp.sqlite"


def _archivo(config: Config, id_: str) -> Path:
    # Con el id y no con el nombre original, que viene de afuera.
    return config.datos / "subidas" / id_


def _registro(config: Config) -> Registro:
    return Registro(ruta_base(config))


def ahora() -> datetime:
    return datetime.now(ZoneInfo("America/Argentina/Buenos_Aires"))


def _elegir_cuenta(usuario: Usuario, lote: LotePorFuente, pedida: str | None) -> str:
    formato = lote.fuente
    if pedida is not None:
        if pedida not in usuario.cuentas or formato not in usuario.cuentas[pedida].formato:
            raise ErrorConfig(f"La cuenta '{pedida}' no existe o no acepta el formato {formato}.")
        return pedida
    # Si ninguna es compatible, el plan explica el motivo.
    aceptan = [clave for clave, c in usuario.cuentas.items() if formato in c.formato]
    posibles = compatibles(lote, usuario) or aceptan
    if len(posibles) != 1:
        cuales = ", ".join(posibles) or "ninguna"
        raise ErrorConfig(f"Elegí la cuenta con --cuenta. Aceptan {formato}: {cuales}.")
    return posibles[0]
