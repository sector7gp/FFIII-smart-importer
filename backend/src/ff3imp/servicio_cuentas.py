"""Configuración de las cuentas de un usuario. La CLI y la API solo llaman a estas funciones.

Las de cuentas.yaml se copian a la base una vez, y desde ahí se cambian por la web.
"""

import logging
import re
import unicodedata
from collections.abc import Callable, Collection

import httpx
from pydantic import BaseModel

from ff3imp.config import Config, Cuenta, ErrorConfig, ReglaTransferencia, Usuario
from ff3imp.cuentas import Cuentas, RepoCuentas
from ff3imp.modelo import Moneda
from ff3imp.revision import DatosInvalidos
from ff3imp.servicio import listar_cuentas, ruta_base

_log = logging.getLogger(__name__)
_MONEDAS = ("ARS", "USD")
_IDENTIFICADOR_MINIMO = 4  # más corto, coincidiría con cualquier archivo


class Formato(BaseModel):
    formato: str
    nombre: str
    tarjeta: bool


def _formato(formato: str, nombre: str, *, tarjeta: bool) -> Formato:
    return Formato(formato=formato, nombre=nombre, tarjeta=tarjeta)


FORMATOS = [
    _formato("visa_galicia_v1", "Visa Galicia, hasta abril de 2026 (PDF)", tarjeta=True),
    _formato("visa_galicia_v2", "Visa Galicia, desde mayo de 2026 (PDF)", tarjeta=True),
    _formato("visa_nacion", "Visa Nación (PDF)", tarjeta=True),
    _formato("mp_mastercard_pdf", "Mastercard de Mercado Pago (PDF)", tarjeta=True),
    _formato("galicia_xlsx", "Banco Galicia (Excel)", tarjeta=False),
    _formato("bna_csv", "Banco Nación (CSV)", tarjeta=False),
    _formato("mp_csv", "Mercado Pago (CSV)", tarjeta=False),
    _formato("payoneer_csv", "Payoneer (CSV)", tarjeta=False),
]


class CuentaDisponible(BaseModel):
    ff3_id: str
    nombre: str
    moneda: Moneda


class CuentaConfigurada(BaseModel):
    clave: str
    ff3_id: str | None
    nombre: str
    moneda: Moneda
    formatos: list[str]
    tarjetas: list[str]
    identificadores: list[str]
    pagos_desde: dict[Moneda, str]
    transferencias: list[ReglaTransferencia]


class Configuracion(BaseModel):
    configuradas: list[CuentaConfigurada]
    disponibles: list[CuentaDisponible]
    formatos: list[Formato]


class DatosCuenta(BaseModel):
    """Lo que se puede cambiar de una cuenta."""

    formatos: list[str]
    tarjetas: list[str]
    identificadores: list[str]
    pagos_desde: dict[Moneda, str]
    transferencias: list[ReglaTransferencia]


class CuentaNoExiste(Exception):
    pass


class CuentaEnUso(Exception):
    pass


def importar(config: Config) -> None:
    """Al arrancar la API. `config` es la de los archivos, sin lo que se cambió por la web."""
    for nombre, usuario in config.usuarios.items():
        if usuario.cuentas and not _repo(config).importar(nombre, usuario.cuentas):
            _log.warning(
                "cuentas.yaml cambió, pero las cuentas de %s ya se administran en la web: no se"
                " usan esos cambios. Para volver a copiarlas: ff3imp importar-cuentas --user %s",
                nombre,
                nombre,
            )


def con_cuentas(config: Config) -> Config:
    """La configuración con las cuentas como quedaron en la web."""
    guardadas = _repo(config).todas()
    return config.model_copy(
        update={
            "usuarios": {
                nombre: Usuario(token_env=u.token_env, cuentas=guardadas[nombre])
                if nombre in guardadas
                else u
                for nombre, u in config.usuarios.items()
            }
        }
    )


def reimportar(config: Config, usuario: str) -> int:
    """Reemplaza las cuentas de la web por las de cuentas.yaml. Devuelve cuántas son."""
    if usuario not in config.usuarios or not (yaml := config.usuarios[usuario].cuentas):
        raise ErrorConfig(f"cuentas.yaml no tiene cuentas de '{usuario}'.")

    def reemplazar(actuales: Cuentas, con_subidas: Callable[[str], bool]) -> Cuentas:
        faltan = [c for c in actuales if c not in yaml and con_subidas(c)]
        if faltan:
            raise ErrorConfig(
                f"No se importó: hay subidas de cuentas que no están en cuentas.yaml"
                f" ({', '.join(faltan)})."
            )
        return dict(yaml)

    _repo(config).modificar(usuario, {}, reemplazar, yaml=yaml)
    return len(yaml)


def ver(
    config: Config, usuario: str, *, transporte: httpx.BaseTransport | None = None
) -> Configuracion:
    en_firefly = listar_cuentas(config, usuario, transporte=transporte)
    nombres = {c.id: c.nombre for c in en_firefly}
    cuentas = config.usuarios[usuario].cuentas
    usadas = {c.ff3_id for c in cuentas.values()}
    return Configuracion(
        configuradas=[_configurada(k, c, nombres) for k, c in cuentas.items()],
        disponibles=[
            CuentaDisponible(ff3_id=c.id, nombre=c.nombre, moneda=c.moneda)
            for c in en_firefly
            if c.activa and c.id not in usadas and c.moneda in _MONEDAS
        ],
        formatos=FORMATOS,
    )


def agregar(
    config: Config,
    usuario: str,
    ff3_id: str,
    datos: DatosCuenta,
    *,
    transporte: httpx.BaseTransport | None = None,
) -> CuentaConfigurada:
    disponibles = {c.ff3_id: c for c in ver(config, usuario, transporte=transporte).disponibles}
    nueva = disponibles.get(ff3_id)
    clave = ""

    def alta(cuentas: Cuentas, _: object) -> Cuentas:
        nonlocal clave
        if nueva is None or ff3_id in {c.ff3_id for c in cuentas.values()}:
            raise DatosInvalidos("ff3_id", "Elegí una de las cuentas disponibles.")
        clave = _clave(nueva.nombre, cuentas)
        base = Cuenta(ff3_id=ff3_id, moneda=nueva.moneda, formato=[])
        return _con_datos(cuentas, clave, base, datos)

    guardada = _cambiar(config, usuario, alta)[clave]
    return _configurada(clave, guardada, {ff3_id: disponibles[ff3_id].nombre})


def editar(
    config: Config,
    usuario: str,
    clave: str,
    datos: DatosCuenta,
    *,
    transporte: httpx.BaseTransport | None = None,
) -> CuentaConfigurada:
    nombres = {c.id: c.nombre for c in listar_cuentas(config, usuario, transporte=transporte)}

    def cambio(cuentas: Cuentas, _: object) -> Cuentas:
        if clave not in cuentas:
            raise CuentaNoExiste
        return _con_datos(cuentas, clave, cuentas[clave], datos)

    return _configurada(clave, _cambiar(config, usuario, cambio)[clave], nombres)


def quitar(config: Config, usuario: str, clave: str) -> None:
    def baja(cuentas: Cuentas, con_subidas: Callable[[str], bool]) -> Cuentas:
        if clave not in cuentas:
            raise CuentaNoExiste
        otras = {k: c for k, c in cuentas.items() if k != clave}
        nombrada = any(
            clave in c.pagos_desde.values() or clave in {r.cuenta for r in c.transferencias}
            for c in otras.values()
        )
        if nombrada or con_subidas(clave):
            raise CuentaEnUso
        return otras

    _cambiar(config, usuario, baja)


def _cambiar(
    config: Config, usuario: str, cambio: Callable[[Cuentas, Callable[[str], bool]], Cuentas]
) -> Cuentas:
    _repo(config).modificar(usuario, config.usuarios[usuario].cuentas, cambio)
    return _repo(config).todas()[usuario]


def _con_datos(cuentas: Cuentas, clave: str, base: Cuenta, d: DatosCuenta) -> Cuentas:
    """Las cuentas con una agregada o cambiada, si los datos son válidos."""
    conocidos = {f.formato for f in FORMATOS}
    if not set(d.formatos) <= conocidos:
        raise DatosInvalidos("formatos", "Hay un formato que no existe.")
    if not all(re.fullmatch(r"[0-9]{4}", t) for t in d.tarjetas):
        raise DatosInvalidos("tarjetas", "Van los últimos 4 dígitos de cada tarjeta.")
    if any(sum(map(str.isalnum, i)) < _IDENTIFICADOR_MINIMO for i in d.identificadores):
        raise DatosInvalidos(
            "identificadores", f"Cada uno tiene que tener {_IDENTIFICADOR_MINIMO} letras o números."
        )
    for moneda, origen in d.pagos_desde.items():
        _otra("pagos_desde", origen, clave, cuentas)
        if cuentas[origen].moneda != moneda:
            raise DatosInvalidos("pagos_desde", f"La cuenta para pagos en {moneda} no es {moneda}.")
    for regla in d.transferencias:
        _otra("transferencias", regla.cuenta, clave, cuentas)
    cambiada = base.model_copy(
        update={
            "formato": _sin_repetir(d.formatos),
            "tarjetas": _sin_repetir(d.tarjetas),
            "identificadores": _sin_repetir(i.strip() for i in d.identificadores),
            "pagos_desde": d.pagos_desde,
            "transferencias": d.transferencias,
        }
    )
    return cuentas | {clave: cambiada}


def _otra(campo: str, nombrada: str, clave: str, cuentas: Collection[str]) -> None:
    if nombrada == clave or nombrada not in cuentas:
        raise DatosInvalidos(campo, "Tiene que ser otra de tus cuentas.")


def _sin_repetir(valores) -> list[str]:
    return list(dict.fromkeys(valores))


def _clave(nombre: str, existentes: Collection[str]) -> str:
    """«Caja de ahorro Nación» → caja_de_ahorro_nacion"""
    ascii_ = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "_", ascii_)[:40].strip("_") or "cuenta"
    clave, n = base, 2
    while clave in existentes:
        clave, n = f"{base}_{n}", n + 1
    return clave


def _configurada(clave: str, c: Cuenta, nombres: dict[str, str]) -> CuentaConfigurada:
    return CuentaConfigurada(
        clave=clave,
        ff3_id=c.ff3_id,
        nombre=nombres.get(c.ff3_id or "", clave),
        moneda=c.moneda,
        formatos=c.formato,
        tarjetas=c.tarjetas,
        identificadores=c.identificadores,
        pagos_desde=c.pagos_desde,
        transferencias=c.transferencias,
    )


def _repo(config: Config) -> RepoCuentas:
    return RepoCuentas(ruta_base(config))
