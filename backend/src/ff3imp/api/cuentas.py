"""Configuración de las cuentas del usuario logueado."""

from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ff3imp import servicio_cuentas
from ff3imp.api.errores import respuestas
from ff3imp.api.sesion import Configuracion, Usuario
from ff3imp.config import ReglaTransferencia
from ff3imp.modelo import Moneda
from ff3imp.revision import DatosInvalidos
from ff3imp.servicio_cuentas import CuentaConfigurada, DatosCuenta

router = APIRouter(prefix="/configuracion/cuentas", tags=["cuentas"])

_Texto = Annotated[str, Field(min_length=1, max_length=100)]
_Textos = Annotated[list[_Texto], Field(max_length=50)]


class Regla(BaseModel):
    model_config = ConfigDict(extra="forbid")

    match: str = Field(min_length=1, max_length=200)
    cuenta: _Texto


class CuentaEditada(BaseModel):
    """Van todos los campos: lo que falte no se puede tomar como "sin cambios"."""

    model_config = ConfigDict(extra="forbid")

    formatos: _Textos
    tarjetas: _Textos
    identificadores: _Textos
    pagos_desde: dict[Moneda, _Texto]
    transferencias: Annotated[list[Regla], Field(max_length=50)]


class CuentaNueva(CuentaEditada):
    ff3_id: _Texto
    formatos: _Textos = []
    tarjetas: _Textos = []
    identificadores: _Textos = []
    pagos_desde: dict[Moneda, _Texto] = {}
    transferencias: Annotated[list[Regla], Field(max_length=50)] = []


@router.get("", responses=respuestas(409, 502))
def ver(
    usuario: Usuario, config: Configuracion, request: Request
) -> servicio_cuentas.Configuracion:
    return servicio_cuentas.ver(config, usuario, transporte=request.app.state.transporte)


@router.post("", status_code=201, responses=respuestas(409, 502))
def agregar(
    datos: CuentaNueva, usuario: Usuario, config: Configuracion, request: Request
) -> CuentaConfigurada:
    return servicio_cuentas.agregar(
        config, usuario, datos.ff3_id, _datos(datos), transporte=request.app.state.transporte
    )


@router.put("/{clave}", responses=respuestas(404, 409, 502))
def editar(
    clave: str, datos: CuentaEditada, usuario: Usuario, config: Configuracion, request: Request
) -> CuentaConfigurada:
    return servicio_cuentas.editar(
        config, usuario, clave, _datos(datos), transporte=request.app.state.transporte
    )


@router.delete("/{clave}", status_code=204, responses=respuestas(404, 409))
def quitar(clave: str, usuario: Usuario, config: Configuracion) -> None:
    servicio_cuentas.quitar(config, usuario, clave)


def _datos(datos: CuentaEditada) -> DatosCuenta:
    reglas = []
    for r in datos.transferencias:
        try:
            reglas.append(ReglaTransferencia(match=r.match, cuenta=r.cuenta))
        except ValueError:
            raise DatosInvalidos("transferencias", "Hay una expresión que no es válida.") from None
    return DatosCuenta(
        **datos.model_dump(exclude={"ff3_id", "transferencias"}), transferencias=reglas
    )
