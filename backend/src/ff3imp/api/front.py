"""Sirve el build del front desde el mismo origen que la API."""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

from ff3imp.config import ErrorConfig


class _Front(StaticFiles):
    def file_response(
        self,
        full_path: str | os.PathLike[str],
        stat_result: os.stat_result,
        scope: Scope,
        status_code: int = 200,
    ) -> Response:
        respuesta = super().file_response(full_path, stat_result, scope, status_code)
        # Los assets llevan un hash en el nombre; el index no, y tiene que verse la versión nueva.
        fijo = Path(full_path).parent.name == "assets"
        respuesta.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if fijo else "no-cache"
        )
        return respuesta


def montar_front(app: FastAPI, carpeta: Path) -> None:
    if not (carpeta / "index.html").is_file():
        raise ErrorConfig("FF3IMP_FRONT no apunta a un build del front: falta index.html.")
    app.mount("/", _Front(directory=carpeta, html=True), name="front")
