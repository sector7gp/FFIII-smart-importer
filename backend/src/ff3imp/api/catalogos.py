"""Cuentas y categorías del usuario."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ff3imp import servicio
from ff3imp.api.errores import respuestas
from ff3imp.api.sesion import Configuracion, Usuario
from ff3imp.ff3 import CategoriaFF3
from ff3imp.servicio import CuentaUsuario

router = APIRouter(tags=["catalogos"], responses=respuestas(409, 502))


class Cuentas(BaseModel):
    cuentas: list[CuentaUsuario]


class Categorias(BaseModel):
    categorias: list[CategoriaFF3]


@router.get("/cuentas")
def cuentas(usuario: Usuario, config: Configuracion, request: Request) -> Cuentas:
    return Cuentas(
        cuentas=servicio.cuentas_de_usuario(
            config, usuario, transporte=request.app.state.transporte
        )
    )


@router.get("/categorias")
def categorias(usuario: Usuario, config: Configuracion, request: Request) -> Categorias:
    lista = servicio.listar_categorias(config, usuario, transporte=request.app.state.transporte)
    return Categorias(categorias=sorted(lista, key=lambda c: c.nombre.casefold()))
