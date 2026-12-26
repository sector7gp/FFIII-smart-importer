"""Banco Galicia: extracto de caja de ahorro en Excel, del más nuevo al más viejo."""

import unicodedata

from ff3imp.lectores import banco
from ff3imp.lectores.base import ErrorLectura, Tabla
from ff3imp.modelo import LotePorFuente, Moneda, MovimientoCrudo, Saldo

_COLUMNAS = ["fecha", "movimiento", "debito", "credito", "saldo parcial"]


class GaliciaXlsx:
    formato = "galicia_xlsx"

    def reconoce(self, contenido: Tabla) -> bool:
        return _encabezado(contenido) is not None

    def identidad(self, contenido: Tabla) -> str:
        """Solo el encabezado: los movimientos nombran cuentas y CUIT de otras personas."""
        return "\n".join(" ".join(fila) for fila in contenido[: _encabezado(contenido)])

    def leer(self, contenido: Tabla, archivo: str, anio: int | None = None) -> LotePorFuente:
        inicio = _encabezado(contenido)
        assert inicio is not None
        moneda = _moneda(_simple(self.identidad(contenido)))
        movimientos, saldos = [], []
        for celdas in reversed(contenido[inicio + 1 :]):
            if not any(celdas):
                continue
            if len(celdas) < len(_COLUMNAS):
                raise ErrorLectura("El archivo tiene una fila incompleta.")
            fecha, texto, debito, credito, saldo = celdas[: len(_COLUMNAS)]
            movimientos.append(
                MovimientoCrudo(
                    fecha=banco.fecha(fecha),
                    descripcion=banco.descripcion(texto),
                    importe=banco.importe(debito) + banco.importe(credito),  # el débito es negativo
                    moneda=moneda,
                )
            )
            saldos.append(banco.importe(saldo))
        if not movimientos:
            raise ErrorLectura("El archivo no tiene movimientos.")
        saldo = Saldo(anterior=saldos[0] - movimientos[0].importe, actual=saldos[-1])
        return banco.lote(self.formato, archivo, moneda, saldo, movimientos)


def _simple(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().strip().lower()


def _encabezado(contenido: Tabla) -> int | None:
    """Posición de la fila con los nombres de las columnas."""
    if not contenido or "galicia" not in _simple(" ".join(contenido[0])):
        return None
    for i, fila in enumerate(contenido[:20]):
        if [_simple(c) for c in fila[: len(_COLUMNAS)]] == _COLUMNAS:
            return i
    return None


def _moneda(encabezado: str) -> Moneda:
    if "dolar" in encabezado or "u$s" in encabezado or "usd" in encabezado:
        return "USD"
    if "peso" in encabezado:
        return "ARS"
    raise ErrorLectura("El archivo no dice en qué moneda está la cuenta.")
