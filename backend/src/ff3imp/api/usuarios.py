"""Administración de usuarios: solo para el administrador."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from ff3imp import servicio_usuarios
from ff3imp.api.errores import ErrorAPI, respuestas
from ff3imp.api.sesion import Configuracion, Usuario
from ff3imp.servicio_usuarios import DatosUsuario


def _solo_admin(usuario: Usuario, config: Configuracion) -> None:
    if usuario != config.admin:
        raise ErrorAPI(403, "no_autorizado", "Solo el administrador puede hacer esto.")


router = APIRouter(prefix="/usuarios", tags=["usuarios"], dependencies=[Depends(_solo_admin)])
Nombre = Annotated[str, Field(max_length=100)]


class ListaUsuarios(BaseModel):
    usuarios: list[DatosUsuario]


class UsuarioNuevo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    usuario: Nombre


class Acceso(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    activo: bool


class ConPasswordProvisoria(BaseModel):
    usuario: DatosUsuario
    password_provisoria: str


@router.get("")
def listar(config: Configuracion) -> ListaUsuarios:
    return ListaUsuarios(usuarios=servicio_usuarios.listar(config))


@router.post("", status_code=201, responses=respuestas(409))
def crear(datos: UsuarioNuevo, config: Configuracion, response: Response) -> ConPasswordProvisoria:
    return _mostrar(response, *servicio_usuarios.crear(config, datos.usuario))


@router.patch("/{usuario}", responses=respuestas(404, 409))
def activar(usuario: str, datos: Acceso, config: Configuracion) -> DatosUsuario:
    return servicio_usuarios.activar(config, usuario, datos.activo)


@router.post("/{usuario}/password", responses=respuestas(404, 409))
def resetear(usuario: str, config: Configuracion, response: Response) -> ConPasswordProvisoria:
    return _mostrar(response, *servicio_usuarios.resetear_password(config, usuario))


def _mostrar(response: Response, usuario: DatosUsuario, password: str) -> ConPasswordProvisoria:
    response.headers["Cache-Control"] = "no-store"
    return ConPasswordProvisoria(usuario=usuario, password_provisoria=password)
