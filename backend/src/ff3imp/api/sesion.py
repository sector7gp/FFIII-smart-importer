"""Login, logout y usuario logueado."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from ff3imp.api.errores import ErrorAPI, respuestas
from ff3imp.auth import DURACION_SESION, DemasiadosIntentos

COOKIE = "ff3imp_sesion"

router = APIRouter(tags=["sesion"])


class DatosLogin(BaseModel):
    usuario: str = Field(max_length=100)
    password: str = Field(max_length=1000)


class UsuarioLogueado(BaseModel):
    usuario: str


def usuario_actual(request: Request) -> str:
    """Dependencia de todos los endpoints con sesión: el usuario sale solo de la cookie."""
    usuario = request.app.state.auth.usuario_de(request.cookies.get(COOKIE))
    if usuario is None:
        raise ErrorAPI(401, "no_autenticado", "Iniciá sesión para continuar.")
    return usuario


Usuario = Annotated[str, Depends(usuario_actual)]


@router.post("/auth/login", responses=respuestas(429))
def login(datos: DatosLogin, request: Request, response: Response) -> UsuarioLogueado:
    try:
        token = request.app.state.auth.login(datos.usuario, datos.password)
    except DemasiadosIntentos as e:
        raise ErrorAPI(
            429,
            "demasiados_intentos",
            "Demasiados intentos fallidos. Probá de nuevo en unos minutos.",
            reintentar_en=e.segundos,
        ) from None
    if token is None:
        raise ErrorAPI(401, "credenciales_invalidas", "Usuario o contraseña incorrectos.")
    response.set_cookie(
        COOKIE,
        token,
        max_age=DURACION_SESION,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return UsuarioLogueado(usuario=datos.usuario)


@router.post("/auth/logout", status_code=204)
def logout(_: Usuario, request: Request, response: Response) -> None:
    response.delete_cookie(
        COOKIE, httponly=True, samesite="strict", secure=request.url.scheme == "https"
    )


@router.get("/me")
def me(usuario: Usuario) -> UsuarioLogueado:
    return UsuarioLogueado(usuario=usuario)
