"""Subida de archivos e historial."""

from typing import Annotated

from fastapi import APIRouter, File, Request, UploadFile
from pydantic import BaseModel

from ff3imp import servicio
from ff3imp.api.errores import ErrorAPI, respuestas
from ff3imp.api.sesion import Usuario
from ff3imp.subidas import Subida

MAXIMO_ARCHIVOS = 20
MAXIMO_BYTES = 20 * 1024 * 1024

router = APIRouter(prefix="/subidas", tags=["subidas"])


class ListaSubidas(BaseModel):
    subidas: list[Subida]


class CuentaElegida(BaseModel):
    cuenta: str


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
    try:
        return servicio.asignar_cuenta(request.app.state.config, usuario, id, datos.cuenta)
    except servicio.CuentaNoPosible:
        raise _invalido("cuenta", "Elegí una de las cuentas posibles.") from None


def _invalido(campo: str, mensaje: str) -> ErrorAPI:
    return ErrorAPI(422, "validacion", "Hay datos inválidos.", campos={campo: mensaje})
