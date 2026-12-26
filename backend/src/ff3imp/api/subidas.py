"""Subida de archivos, historial, revisión y carga."""

from datetime import date
from typing import Annotated, Literal, Self

from fastapi import APIRouter, BackgroundTasks, File, Request, UploadFile
from pydantic import BaseModel, ConfigDict, model_validator

from ff3imp import servicio
from ff3imp.api.errores import ErrorAPI, respuestas
from ff3imp.api.sesion import Usuario
from ff3imp.categorizar import Origen
from ff3imp.modelo import Moneda
from ff3imp.subidas import FilaSubida, Importe, Resumen, Subida

MAXIMO_ARCHIVOS = 20
MAXIMO_BYTES = 20 * 1024 * 1024

router = APIRouter(prefix="/subidas", tags=["subidas"])


class ListaSubidas(BaseModel):
    subidas: list[Subida]


class CuentaElegida(BaseModel):
    cuenta: str


class MovimientoPlan(BaseModel):
    id: str
    fecha: date
    descripcion: str
    importe: Importe
    moneda: Moneda
    cuota: str | None
    tipo: Literal["gasto", "ingreso", "transferencia"]
    contraparte: str | None
    categoria: str | None
    categoria_origen: Origen | None
    estado: Literal["nuevo", "duplicado", "excluido"]
    flags: list[str]
    cargado: bool


class PlanSubida(BaseModel):
    subida: Subida
    movimientos: list[MovimientoPlan]


class Correccion(BaseModel):
    """Solo se aplican los campos que se mandan: `null` no es lo mismo que no mandarlo."""

    model_config = ConfigDict(extra="forbid")

    categoria: str | None = None
    excluido: bool = False
    contraparte: str | None = None

    @model_validator(mode="after")
    def _alguno(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("hace falta al menos un campo")
        return self


class MovimientoCorregido(BaseModel):
    movimiento: MovimientoPlan
    resumen: Resumen


@router.post("", status_code=201, responses=respuestas(413))
def subir(
    usuario: Usuario, request: Request, archivos: Annotated[list[UploadFile], File()]
) -> ListaSubidas:
    if len(archivos) > MAXIMO_ARCHIVOS:
        raise _invalido("archivos", f"Se pueden subir hasta {MAXIMO_ARCHIVOS} archivos por vez.")
    for a in archivos:
        if (a.size or 0) > MAXIMO_BYTES:
            raise ErrorAPI(
                413, "archivo_muy_grande", "El archivo supera los 20 MB.", archivo=a.filename
            )
    config = request.app.state.config
    return ListaSubidas(
        subidas=[
            servicio.subir_archivo(config, usuario, a.filename or "archivo", a.file.read())
            for a in archivos
        ]
    )


@router.get("")
def historial(usuario: Usuario, request: Request) -> ListaSubidas:
    return ListaSubidas(subidas=servicio.historial(request.app.state.config, usuario))


@router.get("/{id}", responses=respuestas(404))
def una(id: str, usuario: Usuario, request: Request) -> Subida:
    return servicio.ver_subida(request.app.state.config, usuario, id)


@router.delete("/{id}", status_code=204, responses=respuestas(404, 409))
def descartar(id: str, usuario: Usuario, request: Request) -> None:
    servicio.descartar_subida(request.app.state.config, usuario, id)


@router.post("/{id}/cuenta", responses=respuestas(404, 409))
def asignar_cuenta(id: str, datos: CuentaElegida, usuario: Usuario, request: Request) -> Subida:
    return servicio.asignar_cuenta(request.app.state.config, usuario, id, datos.cuenta)


@router.get("/{id}/plan", responses=respuestas(404, 409, 502))
def plan(id: str, usuario: Usuario, request: Request) -> PlanSubida:
    estado = request.app.state
    subida, filas = servicio.ver_plan(estado.config, usuario, id, transporte=estado.transporte)
    return PlanSubida(subida=subida, movimientos=[_movimiento(f) for f in filas])


@router.patch("/{id}/movimientos/{mid}", responses=respuestas(404, 409, 502))
def corregir(
    id: str, mid: str, datos: Correccion, usuario: Usuario, request: Request
) -> MovimientoCorregido:
    estado = request.app.state
    fila, resumen = servicio.corregir_movimiento(
        estado.config,
        usuario,
        id,
        mid,
        datos.model_dump(exclude_unset=True),
        transporte=estado.transporte,
    )
    return MovimientoCorregido(movimiento=_movimiento(fila), resumen=resumen)


@router.post("/{id}/cargar", status_code=202, responses=respuestas(404, 409))
def cargar(id: str, usuario: Usuario, request: Request, tareas: BackgroundTasks) -> Subida:
    estado = request.app.state
    subida = servicio.iniciar_carga(estado.config, usuario, id)
    tareas.add_task(
        servicio.ejecutar_carga, estado.config, usuario, id, transporte=estado.transporte
    )
    return subida


def _movimiento(f: FilaSubida) -> MovimientoPlan:
    m = f.movimiento
    return MovimientoPlan(
        id=f.id,
        fecha=m.fecha,
        descripcion=m.descripcion,
        importe=m.importe,
        moneda=m.moneda,
        cuota=m.cuota,
        tipo=m.tipo,
        contraparte=m.contraparte,
        categoria=m.categoria,
        categoria_origen=f.categoria_origen,
        estado=f.estado,
        flags=m.flags,
        cargado=f.cargado,
    )


def _invalido(campo: str, mensaje: str) -> ErrorAPI:
    return ErrorAPI(422, "validacion", "Hay datos inválidos.", campos={campo: mensaje})
