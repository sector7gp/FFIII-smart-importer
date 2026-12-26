"""Lectores de extractos: uno por formato."""

from pathlib import Path

from ff3imp.lectores.base import ErrorLectura, LectorPDF, texto_de_pdf
from ff3imp.lectores.mp_mastercard_pdf import MPMastercardPDF
from ff3imp.lectores.visa_galicia_v1 import VisaGaliciaV1
from ff3imp.lectores.visa_galicia_v2 import VisaGaliciaV2
from ff3imp.lectores.visa_nacion import VisaNacion
from ff3imp.modelo import LotePorFuente

__all__ = ["LECTORES_PDF", "ErrorLectura", "FormatoDesconocido", "leer_pdf", "reconocer"]

LECTORES_PDF: tuple[LectorPDF, ...] = (
    VisaGaliciaV1(),
    VisaGaliciaV2(),
    VisaNacion(),
    MPMastercardPDF(),
)


class FormatoDesconocido(Exception):
    """Ningún lector reconoce el archivo."""


def reconocer(texto: str) -> LectorPDF:
    for lector in LECTORES_PDF:
        if lector.reconoce(texto):
            return lector
    raise FormatoDesconocido("Formato no reconocido.")


def leer_pdf(ruta: Path, anio: int | None = None) -> LotePorFuente:
    """Lee un resumen. `anio` es el del cierre, para los que no lo traen."""
    texto = texto_de_pdf(ruta)
    return reconocer(texto).leer(texto, ruta.name, anio)
