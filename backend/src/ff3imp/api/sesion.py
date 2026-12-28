"""Login, logout y perfil del usuario logueado."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ff3imp import servicio_usuarios
from ff3imp.api.errores import ErrorAPI, respuestas
from ff3imp.auth import DURACION_SESION
from ff3imp.config import Config
from ff3imp.servicio_usuarios import Perfil

COOKIE = "ff3imp_sesion"

router = APIRouter(tags=["sesion"])


class DatosLogin(BaseModel):
    usuario: str = Field(max_length=100)
    password: str = Field(max_length=1000)


class CambioNombre(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str | None = Field(max_length=1000)


class CambioPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actual: str = Field(max_length=1000)
    nueva: str = Field(max_length=1000)


class TokenNuevo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(max_length=5000)


class TokenGuardado(BaseModel):
    usuario_firefly: str


def _configuracion(request: Request) -> Config:
    """Se arma en cada pedido: los usuarios de la web pueden cambiar sin reiniciar."""
    return servicio_usuarios.vigente(request.app.state.config)


Configuracion = Annotated[Config, Depends(_configuracion)]


def _con_sesion(request: Request) -> str:
    usuario = request.app.state.auth.usuario_de(request.cookies.get(COOKIE))
    if usuario is None:
        raise ErrorAPI(401, "no_autenticado", "Iniciá sesión para continuar.")
    return usuario


# Solo para lo que se puede hacer con una contraseña provisoria; el resto usa `Usuario`.
ConSesion = Annotated[str, Depends(_con_sesion)]


def usuario_actual(usuario: ConSesion, config: Configuracion) -> str:
    """Dependencia de los endpoints con sesión: el usuario sale solo de la cookie."""
    if servicio_usuarios.debe_cambiar_password(config, usuario):
        raise ErrorAPI(403, "cambiar_password", "Cambiá la contraseña provisoria para continuar.")
    return usuario


Usuario = Annotated[str, Depends(usuario_actual)]


@router.post("/auth/login", responses=respuestas(429))
def login(datos: DatosLogin, request: Request, response: Response, config: Configuracion) -> Perfil:
    if not _entrar(datos.usuario, datos.password, request, response):
        raise ErrorAPI(401, "credenciales_invalidas", "Usuario o contraseña incorrectos.")
    servicio_usuarios.conocer_email(config, datos.usuario, transporte=request.app.state.transporte)
    return servicio_usuarios.perfil(config, datos.usuario)


@router.post("/auth/logout", status_code=204)
def logout(_: ConSesion, request: Request, response: Response) -> None:
    response.delete_cookie(
        COOKIE, httponly=True, samesite="strict", secure=request.url.scheme == "https"
    )


@router.get("/me")
def me(usuario: ConSesion, config: Configuracion) -> Perfil:
    return servicio_usuarios.perfil(config, usuario)


@router.put("/me/nombre")
def cambiar_nombre(datos: CambioNombre, usuario: Usuario, config: Configuracion) -> Perfil:
    return servicio_usuarios.cambiar_nombre(config, usuario, datos.nombre)


@router.put("/me/password", status_code=204, responses=respuestas(409, 429))
def cambiar_password(
    datos: CambioPassword,
    usuario: ConSesion,
    config: Configuracion,
    request: Request,
    response: Response,
) -> None:
    auth = request.app.state.auth
    servicio_usuarios.cambiar_password(config, auth, usuario, datos.actual, datos.nueva)
    _entrar(usuario, datos.nueva, request, response)  # la sesión anterior ya no sirve


@router.put("/me/token", responses=respuestas(409, 502))
def guardar_token(
    datos: TokenNuevo, usuario: Usuario, config: Configuracion, request: Request
) -> TokenGuardado:
    email = servicio_usuarios.guardar_token(
        config, usuario, datos.token, transporte=request.app.state.transporte
    )
    return TokenGuardado(usuario_firefly=email)


def _entrar(usuario: str, password: str, request: Request, response: Response) -> bool:
    token = request.app.state.auth.login(usuario, password)
    if token is None:
        return False
    response.set_cookie(
        COOKIE,
        token,
        max_age=DURACION_SESION,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return True
