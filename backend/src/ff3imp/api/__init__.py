"""API JSON del importador. El contrato está en docs/api.md."""

import httpx
from fastapi import FastAPI

from ff3imp import servicio, servicio_cuentas, servicio_usuarios
from ff3imp.api import catalogos, cuentas, sesion, subidas, usuarios
from ff3imp.api.errores import RESPUESTAS_COMUNES, registrar_errores
from ff3imp.api.front import montar_front
from ff3imp.auth import Autenticador
from ff3imp.config import Config, ErrorConfig, cargar_config


def crear_app(
    config: Config | None = None, *, transporte: httpx.BaseTransport | None = None
) -> FastAPI:
    """Para desarrollo: `uvicorn --factory ff3imp.api:crear_app --port 8000`."""
    config = config or cargar_config()
    if config.secreto_sesion is None:
        raise ErrorConfig("Falta WEB_SESSION_SECRET en el .env.")
    app = FastAPI(
        title="ff3imp",
        version="0.5",
        docs_url=None,
        redoc_url=None,
        responses=RESPUESTAS_COMUNES,
    )
    servicio_cuentas.importar(config)
    servicio.recuperar_cargas(servicio_usuarios.vigente(config))
    app.state.config = config
    app.state.transporte = transporte
    try:
        app.state.auth = Autenticador(
            config.secreto_sesion, lambda u: servicio_usuarios.credencial(config, u)
        )
    except ValueError:
        raise ErrorConfig("WEB_SESSION_SECRET tiene que tener al menos 32 caracteres.") from None
    registrar_errores(app)
    app.include_router(sesion.router, prefix="/api")
    app.include_router(catalogos.router, prefix="/api")
    app.include_router(subidas.router, prefix="/api")
    app.include_router(usuarios.router, prefix="/api")
    app.include_router(cuentas.router, prefix="/api")
    if config.front:
        montar_front(app, config.front)  # al final: atiende todo lo que no es de la API
    return app
