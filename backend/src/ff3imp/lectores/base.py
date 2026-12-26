"""Lo común a todos los lectores."""

import re
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Protocol

from ff3imp.modelo import LotePorFuente, Moneda, MovimientoCrudo

# Importe argentino, con el signo menos adelante o atrás: 1.234,56  -1.234,56  1.234,56-
IMPORTE = r"-?[\d.]+,\d\d-?"

_MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


class ErrorLectura(Exception):
    """Se reconoció el formato, pero no se pudo leer. El mensaje no incluye datos del archivo."""


class FaltaPdftotext(ErrorLectura):
    """Problema de la instalación, no del archivo."""


class LectorPDF(Protocol):
    formato: str

    def reconoce(self, texto: str) -> bool: ...

    def leer(self, texto: str, archivo: str, anio: int | None = None) -> LotePorFuente: ...


def texto_de_pdf(ruta: Path) -> str:
    """Texto del PDF con las columnas alineadas, que es de lo que dependen los lectores."""
    try:
        r = subprocess.run(
            ["pdftotext", "-q", "-layout", "-enc", "UTF-8", str(ruta.resolve()), "-"],
            capture_output=True,
            timeout=60,
        )
    except FileNotFoundError:
        raise FaltaPdftotext("Falta instalar pdftotext (paquete poppler).") from None
    except subprocess.TimeoutExpired:
        raise ErrorLectura("El PDF tardó demasiado en leerse.") from None
    if r.returncode != 0:
        raise ErrorLectura("No se pudo abrir el PDF: está dañado o tiene contraseña.")
    texto = r.stdout.decode("utf-8", "replace")
    if not texto.strip():
        raise ErrorLectura("El PDF no tiene texto: puede ser un escaneo.")
    return texto


def a_decimal(importe: str) -> Decimal:
    negativo = importe.startswith("-") or importe.endswith("-")
    valor = Decimal(importe.strip("-").replace(".", "").replace(",", "."))
    return -valor if negativo else valor


def mes(nombre: str) -> int:
    """Número de mes a partir del nombre, completo o abreviado."""
    try:
        # "setiembre" también es válido.
        return _MESES.index(nombre.lower()[:3].replace("set", "sep")) + 1
    except ValueError:
        raise ErrorLectura("El archivo tiene un mes que no se reconoce.") from None


def fecha(dia: str | int, mes_: str | int, anio: str | int) -> date:
    """Fecha a partir de sus partes; un año de dos dígitos es de este siglo."""
    try:
        return date(int(anio) % 100 + 2000, int(mes_), int(dia))
    except ValueError:
        raise ErrorLectura("El archivo tiene una fecha inválida.") from None


def buscar(patron: str, texto: str, que: str) -> re.Match[str]:
    m = re.search(patron, texto, re.MULTILINE)
    if m is None:
        raise ErrorLectura(f"No se encontró {que} en el resumen.")
    return m


class Consumos:
    """Junta los movimientos de un resumen de tarjeta, en el orden del extracto.

    Los resúmenes nombran la tarjeta recién en el total, después de sus consumos: por eso se
    asigna al final de cada bloque. Lo que no queda en ningún bloque va sin tarjeta.
    """

    def __init__(self) -> None:
        self._filas: list[dict] = []
        self._sin_asignar: list[dict] = []

    def agregar(
        self,
        fecha: date,
        descripcion: str,
        deuda: Decimal,
        moneda: Moneda,
        comprobante: str | None = None,
        cuota: str | None = None,
    ) -> None:
        """`deuda` lleva el signo del resumen (un consumo es positivo): acá se invierte."""
        if deuda == 0:
            return
        fila = {
            "fecha": fecha,
            "descripcion": descripcion.strip(),
            "importe": -deuda,
            "moneda": moneda,
            "comprobante": comprobante,
            "cuota": cuota,
        }
        self._filas.append(fila)
        if comprobante:
            self._sin_asignar.append(fila)

    def cerrar_tarjeta(self, ultimos4: str) -> None:
        for fila in self._sin_asignar:
            fila["tarjeta"] = ultimos4
        self._sin_asignar.clear()

    def movimientos(self) -> list[MovimientoCrudo]:
        return [MovimientoCrudo(**fila) for fila in self._filas]
