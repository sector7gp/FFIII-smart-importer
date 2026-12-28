"""Forma única de los errores de la API (docs/api.md, "Errores")."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from ff3imp.auth import DemasiadosIntentos
from ff3imp.config import ErrorConfig, FaltaToken
from ff3imp.ff3 import ErrorFF3
from ff3imp.revision import DatosInvalidos
from ff3imp.servicio import CuentaNoCoincide
from ff3imp.servicio_cuentas import CuentaEnUso, CuentaNoExiste
from ff3imp.servicio_usuarios import (
    DefinidoEnServidor,
    TokenDeOtroUsuario,
    UsuarioExistente,
    UsuarioNoExiste,
)
from ff3imp.subidas import EstadoInvalido, SubidaNoExiste

_log = logging.getLogger(__name__)


class DetalleError(BaseModel):
    codigo: str
    mensaje: str
    detalle: dict[str, Any]


class RespuestaError(BaseModel):
    error: DetalleError


def respuestas(*estados: int) -> dict[int | str, dict[str, Any]]:
    """Errores que puede dar un endpoint, para el OpenAPI."""
    return {estado: {"model": RespuestaError} for estado in estados}


RESPUESTAS_COMUNES = respuestas(401, 403, 422, 500)


class ErrorAPI(Exception):
    def __init__(self, estado: int, codigo: str, mensaje: str, **detalle: Any) -> None:
        self.estado = estado
        self.codigo = codigo
        self.mensaje = mensaje
        self.detalle = detalle
        super().__init__(mensaje)


def _json(estado: int, codigo: str, mensaje: str, detalle: dict[str, Any]) -> JSONResponse:
    error = DetalleError(codigo=codigo, mensaje=mensaje, detalle=detalle)
    return JSONResponse(RespuestaError(error=error).model_dump(), estado)


def registrar_errores(app: FastAPI) -> None:
    @app.exception_handler(ErrorAPI)
    def _(_: Request, e: ErrorAPI) -> JSONResponse:
        return _json(e.estado, e.codigo, e.mensaje, e.detalle)

    @app.exception_handler(DemasiadosIntentos)
    def _(_: Request, e: DemasiadosIntentos) -> JSONResponse:
        mensaje = "Demasiados intentos fallidos. Probá de nuevo en unos minutos."
        return _json(429, "demasiados_intentos", mensaje, {"reintentar_en": e.segundos})

    @app.exception_handler(FaltaToken)
    def _(_: Request, e: FaltaToken) -> JSONResponse:
        return _json(409, "falta_token", "Falta el token de Firefly de este usuario.", {})

    @app.exception_handler(UsuarioNoExiste)
    def _(_: Request, e: UsuarioNoExiste) -> JSONResponse:
        return _json(404, "no_encontrado", "El usuario no existe.", {})

    @app.exception_handler(CuentaNoExiste)
    def _(_: Request, e: CuentaNoExiste) -> JSONResponse:
        return _json(404, "no_encontrado", "La cuenta no existe.", {})

    @app.exception_handler(CuentaEnUso)
    def _(_: Request, e: CuentaEnUso) -> JSONResponse:
        mensaje = "La cuenta tiene subidas o la usa otra cuenta. Podés dejarla sin formatos."
        return _json(409, "cuenta_en_uso", mensaje, {})

    @app.exception_handler(UsuarioExistente)
    def _(_: Request, e: UsuarioExistente) -> JSONResponse:
        return _json(409, "usuario_existente", "Ya hay un usuario con ese nombre.", {})

    @app.exception_handler(DefinidoEnServidor)
    def _(_: Request, e: DefinidoEnServidor) -> JSONResponse:
        return _json(409, "definido_en_servidor", "Este usuario se administra en el servidor.", {})

    @app.exception_handler(TokenDeOtroUsuario)
    def _(_: Request, e: TokenDeOtroUsuario) -> JSONResponse:
        mensaje = "El token es de otro usuario de Firefly. Creá uno con tu propia sesión."
        return _json(409, "token_de_otro_usuario", mensaje, {})

    @app.exception_handler(ErrorFF3)
    def _(_: Request, e: ErrorFF3) -> JSONResponse:
        return _json(502, "firefly_error", str(e), {})

    @app.exception_handler(SubidaNoExiste)
    def _(_: Request, e: SubidaNoExiste) -> JSONResponse:
        return _json(404, "no_encontrado", "La subida o el movimiento no existe.", {})

    @app.exception_handler(EstadoInvalido)
    def _(_: Request, e: EstadoInvalido) -> JSONResponse:
        mensaje = "El estado de la subida no permite esa operación."
        return _json(409, "estado_invalido", mensaje, {"estado": e.estado})

    @app.exception_handler(DatosInvalidos)
    def _(_: Request, e: DatosInvalidos) -> JSONResponse:
        return _json(422, "validacion", e.mensaje, {"campos": {e.campo: e.detalle}})

    @app.exception_handler(CuentaNoCoincide)
    def _(_: Request, e: CuentaNoCoincide) -> JSONResponse:
        return _json(409, "cuenta_no_coincide", str(e), {"cuenta": e.cuenta})

    @app.exception_handler(ErrorConfig)
    def _(_: Request, e: ErrorConfig) -> JSONResponse:
        _log.error("Configuración: %s", e)
        return _json(500, "interno", "El servidor no está bien configurado.", {})

    @app.exception_handler(RequestValidationError)
    def _(_: Request, e: RequestValidationError) -> JSONResponse:
        # Sin el valor recibido: puede ser una contraseña.
        campos = {
            ".".join(map(str, err["loc"][1:])) or "cuerpo": (
                "Falta este campo." if err["type"] == "missing" else "El valor no es válido."
            )
            for err in e.errors()
        }
        return _json(422, "validacion", "Hay datos inválidos.", {"campos": campos})

    @app.exception_handler(HTTPException)
    def _(_: Request, e: HTTPException) -> JSONResponse:
        return _json(e.status_code, "no_encontrado", "La dirección pedida no existe.", {})

    @app.exception_handler(Exception)
    def _(_: Request, e: Exception) -> JSONResponse:
        return _json(500, "interno", "Ocurrió un error inesperado.", {})
