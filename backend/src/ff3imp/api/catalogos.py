"""Cuentas y categorías del usuario."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ff3imp import servicio
from ff3imp.api.errores import respuestas
from ff3imp.api.sesion import Usuario
from ff3imp.ff3 import CategoriaFF3
from ff3imp.servicio import CuentaUsuario

router = APIRouter(tags=["catalogos"], responses=respuestas(502))


class Cuentas(BaseModel):
    cuentas: list[CuentaUsuario]


class Categorias(BaseModel):
    categorias: list[CategoriaFF3]


@router.get("/cuentas")
def cuentas(usuario: Usuario, request: Request) -> Cuentas:
    estado = request.app.state
    return Cuentas(
        cuentas=servicio.cuentas_de_usuario(estado.config, usuario, transporte=estado.transporte)
    )


@router.get("/categorias")
def categorias(usuario: Usuario, request: Request) -> Categorias:
    estado = request.app.state
    lista = servicio.listar_categorias(estado.config, usuario, transporte=estado.transporte)
    return Categorias(categorias=sorted(lista, key=lambda c: c.nombre.casefold()))
