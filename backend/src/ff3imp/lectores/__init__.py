"""Lectores de extractos: uno por formato."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ff3imp.lectores.base import (
    ErrorLectura,
    Lector,
    LectorPDF,
    Tabla,
    tabla_de_xlsx,
    texto_de_csv,
    texto_de_pdf,
)
from ff3imp.lectores.bna_csv import BNACsv
from ff3imp.lectores.galicia_xlsx import GaliciaXlsx
from ff3imp.lectores.mp_csv import MPCsv
from ff3imp.lectores.mp_mastercard_pdf import MPMastercardPDF
from ff3imp.lectores.payoneer_csv import PayoneerCsv
from ff3imp.lectores.visa_galicia_v1 import VisaGaliciaV1
from ff3imp.lectores.visa_galicia_v2 import VisaGaliciaV2
from ff3imp.lectores.visa_nacion import VisaNacion
from ff3imp.modelo import LotePorFuente

__all__ = [
    "LECTORES_CSV",
    "LECTORES_PDF",
    "LECTORES_XLSX",
    "Abierto",
    "ErrorLectura",
    "FormatoDesconocido",
    "abrir",
    "leer_archivo",
    "reconocer",
]

LECTORES_PDF: tuple[LectorPDF, ...] = (
    VisaGaliciaV1(),
    VisaGaliciaV2(),
    VisaNacion(),
    MPMastercardPDF(),
)
LECTORES_XLSX: tuple[Lector[Tabla], ...] = (GaliciaXlsx(),)
LECTORES_CSV: tuple[Lector[str], ...] = (BNACsv(), MPCsv(), PayoneerCsv())


class FormatoDesconocido(Exception):
    """Ningún lector reconoce el archivo."""


@dataclass(frozen=True)
class Abierto:
    """Un archivo del que ya se sabe el formato, todavía sin leer."""

    lector: LectorPDF | Lector[Any]
    contenido: Any
    identidad: str  # la parte del archivo que dice de quién es

    @property
    def formato(self) -> str:
        return self.lector.formato

    def leer(self, archivo: str, anio: int | None = None) -> LotePorFuente:
        """`anio` es el del cierre, para los resúmenes que no lo traen."""
        return self.lector.leer(self.contenido, archivo, anio)


def reconocer[L: LectorPDF | Lector[Any]](contenido: Any, lectores: Sequence[L]) -> L:
    for lector in lectores:
        if lector.reconoce(contenido):
            return lector
    raise FormatoDesconocido("Formato no reconocido.")


def abrir(ruta: Path) -> Abierto:
    """Reconoce el formato por el contenido: el nombre del archivo no se tiene en cuenta."""
    with ruta.open("rb") as f:
        inicio = f.read(1024)
    if b"%PDF-" in inicio:
        texto = texto_de_pdf(ruta)
        # Un resumen de tarjeta es todo del titular.
        return Abierto(reconocer(texto, LECTORES_PDF), texto, identidad=texto)
    if inicio.startswith(b"PK\x03\x04"):
        contenido, lectores = tabla_de_xlsx(ruta), LECTORES_XLSX
    elif b"\0" not in inicio:
        contenido, lectores = texto_de_csv(ruta), LECTORES_CSV
    else:
        raise FormatoDesconocido("Formato no reconocido.")
    lector = reconocer(contenido, lectores)
    return Abierto(lector, contenido, identidad=lector.identidad(contenido))


def leer_archivo(ruta: Path, anio: int | None = None) -> LotePorFuente:
    return abrir(ruta).leer(ruta.name, anio)
