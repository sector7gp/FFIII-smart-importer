"""Los fixtures son ficticios: imitan la salida de `pdftotext -layout` de cada resumen."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from ff3imp.lectores import (
    LECTORES_PDF,
    ErrorLectura,
    FormatoDesconocido,
    leer_archivo,
    reconocer,
)
from ff3imp.lectores.base import a_decimal, fecha, mes, texto_de_pdf
from ff3imp.lectores.mp_mastercard_pdf import _anio
from ff3imp.normalizar import controlar_saldo, normalizar

FIXTURES = Path(__file__).parent / "fixtures"
FORMATOS = [lector.formato for lector in LECTORES_PDF]


def texto(formato):
    return (FIXTURES / f"{formato}.txt").read_text("utf-8")


def leer(formato, archivo="resumen-2026.pdf"):
    contenido = texto(formato)
    return reconocer(contenido, LECTORES_PDF).leer(contenido, archivo)


def filas(movimientos):
    return [
        (f"{m.fecha:%d/%m/%y}", m.descripcion, str(m.importe), m.moneda, m.cuota, m.tarjeta)
        for m in movimientos
    ]


@pytest.mark.parametrize("formato", FORMATOS)
def test_solo_su_lector_reconoce_cada_formato(formato):
    assert [x.formato for x in LECTORES_PDF if x.reconoce(texto(formato))] == [formato]


@pytest.mark.parametrize("formato", FORMATOS)
def test_cierra_contra_su_total(formato):
    controles = controlar_saldo(leer(formato))
    assert [c.moneda for c in controles] == ["ARS", "USD"]
    assert all(c.cierra for c in controles)


@pytest.mark.parametrize("formato", FORMATOS)
def test_si_falta_una_linea_no_cierra(formato):
    contenido = "\n".join(li for li in texto(formato).splitlines() if "EJEMPLO  " not in li)
    lote = reconocer(contenido, LECTORES_PDF).leer(contenido, "resumen-2026.pdf")
    assert not all(c.cierra for c in controlar_saldo(lote))


def test_visa_galicia_v1():
    lote = leer("visa_galicia_v1")
    assert lote.periodo.cierre_anterior == date(2026, 10, 8)
    assert lote.periodo.cierre_actual == date(2026, 11, 5)
    assert filas(normalizar(lote, "usuario1", "visa")) == [
        ("16/10/26", "SU PAGO EN PESOS", "90000.00", "ARS", None, "0000"),
        ("16/10/26", "SU PAGO EN USD", "10.00", "USD", None, "0000"),
        ("16/10/26", "DEV.IMP. RG 5617 30%( 33333,33)", "10000.00", "ARS", None, "0000"),
        ("15/10/26", "TIENDA EJEMPLO", "-65000.00", "ARS", "07/12", "1111"),
        ("01/11/26", "FERRETERIA EJEMPLO", "-5000.50", "ARS", "03/03", "1111"),
        ("10/10/26", "PEAJE EJEMPLO", "-1192.99", "ARS", None, "1111"),
        ("10/10/26", "PEAJE EJEMPLO", "-1192.99", "ARS", None, "1111"),
        ("02/11/26", "SERVICIO WEB EJEMPLO", "-6.77", "USD", None, "1111"),
        ("03/11/26", "LIBRERIA EJEMPLO", "-2000.00", "ARS", None, "2222"),
        ("05/11/26", "IVA RG 4240 21%( 1000,00)", "-210.00", "ARS", None, "0000"),
    ]


def test_visa_nacion():
    lote = leer("visa_nacion")
    assert lote.periodo.cierre_anterior == date(2026, 9, 24)
    assert filas(normalizar(lote, "usuario1", "visa")) == [
        ("06/10/26", "SU PAGO EN PESOS", "48000.00", "ARS", None, "0000"),
        ("21/09/26", "IMPUESTO EJEMPLO", "-49000.18", "ARS", None, "3333"),
        ("20/10/26", "IMPUESTO EJEMPLO", "-49000.18", "ARS", None, "3333"),
    ]


def test_visa_galicia_v2():
    lote = leer("visa_galicia_v2")
    assert lote.periodo.cierre_anterior == date(2026, 11, 5)
    assert lote.periodo.cierre_actual == date(2026, 12, 10)
    deuda = "TRANSFERENCIA DEUDA 6,77 TC1500,000"
    assert filas(normalizar(lote, "usuario1", "visa")) == [
        ("13/11/26", deuda, "-10155.00", "ARS", None, "0000"),
        ("13/11/26", deuda, "6.77", "USD", None, "0000"),
        ("15/11/26", "SU PAGO EN PESOS", "84751.48", "ARS", None, "0000"),
        ("15/11/26", "TIENDA EJEMPLO", "-65000.00", "ARS", "08/12", "1111"),
        ("08/11/26", "PEAJE EJEMPLO", "-1300.00", "ARS", None, "1111"),
        ("29/11/26", "SERVICIO WEB EJEMPLO", "-0.90", "USD", None, "1111"),
        ("01/12/26", "LIBRERIA EJEMPLO", "-2500.00", "ARS", None, "2222"),
        ("10/12/26", "DB IVA $ 21% 1.000,00", "-210.00", "ARS", None, "0000"),
    ]


def test_mp_mastercard_cruza_el_anio_y_usa_la_tarjeta_configurada():
    lote = leer("mp_mastercard_pdf")
    assert lote.periodo.cierre_anterior == date(2025, 12, 27)
    assert lote.periodo.cierre_actual == date(2026, 1, 27)
    assert filas(normalizar(lote, "usuario1", "mp", tarjeta="4444")) == [
        ("02/01/26", "Pago del resumen", "50000.00", "ARS", None, "0000"),
        ("05/01/26", "HERRAMIENTAS EJEMPLO", "-35000.00", "ARS", "03/06", "4444"),
        ("28/12/25", "LIBRERIA EJEMPLO", "-11500.50", "ARS", None, "4444"),
        ("10/01/26", "SERVICIO WEB EJEMPLO", "-5.00", "USD", None, "4444"),
    ]


def test_cuotas_de_la_misma_compra_en_resumenes_seguidos_no_son_duplicados():
    ids = [
        m.external_id
        for formato in ("visa_galicia_v1", "visa_galicia_v2")
        for m in normalizar(leer(formato), "usuario1", "visa")
        if m.descripcion == "TIENDA EJEMPLO"
    ]
    assert len(set(ids)) == 2


@pytest.mark.parametrize(
    ("archivo", "hoy", "esperado"),
    [
        ("resumen-2025-10.pdf", date(2026, 12, 1), 2025),
        ("resumen.pdf", date(2026, 12, 1), 2026),
        # en enero, el último cierre de octubre es del año anterior
        ("resumen.pdf", date(2027, 1, 5), 2026),
        # el nombre trae la fecha de descarga, no la del resumen
        ("bajado-2027-01-05.pdf", date(2027, 1, 5), 2026),
    ],
)
def test_anio_de_un_cierre_del_27_de_octubre(archivo, hoy, esperado):
    assert _anio(archivo, 27, 10, hoy) == esperado


def test_mp_el_anio_explicito_tiene_prioridad():
    contenido = texto("mp_mastercard_pdf")
    lote = reconocer(contenido, LECTORES_PDF).leer(contenido, "resumen-2026.pdf", 2024)
    assert lote.periodo.cierre_actual.year == 2024


def test_formato_desconocido():
    with pytest.raises(FormatoDesconocido):
        reconocer("otra cosa", LECTORES_PDF)


@pytest.mark.parametrize("formato", FORMATOS)
def test_sin_total_es_un_error_de_lectura(formato):
    contenido = texto(formato)
    lector = reconocer(contenido, LECTORES_PDF)
    for total in ("SALDO ACTUAL", "TOTAL A PAGAR", "Total a pagar"):
        contenido = contenido.replace(total, "")
    with pytest.raises(ErrorLectura):
        lector.leer(contenido, "resumen-2026.pdf")


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [("1.234,56", "1234.56"), ("1.234,56-", "-1234.56"), ("-1.234,56", "-1234.56")],
)
def test_a_decimal(entrada, esperado):
    assert a_decimal(entrada) == Decimal(esperado)


def test_meses_y_fechas_invalidas():
    assert [mes("Ene"), mes("setiembre"), mes("dic")] == [1, 9, 12]
    with pytest.raises(ErrorLectura):
        mes("xyz")
    with pytest.raises(ErrorLectura):
        fecha(31, 2, 26)


def _pdf(contenido: str) -> bytes:
    """PDF mínimo de una página, con una línea de texto por renglón."""
    lineas = "".join(f"({li}) Tj T* " for li in contenido.splitlines())
    flujo = f"BT /F1 6 Tf 8 TL 20 780 Td {lineas}ET".encode("latin-1")
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(flujo), flujo),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>",
    ]
    salida, posiciones = b"%PDF-1.4\n", []
    for n, objeto in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n%s\nendobj\n" % (n, objeto)
    tabla = b"".join(b"%010d 00000 n \n" % p for p in posiciones)
    return salida + (
        b"xref\n0 6\n0000000000 65535 f \n%strailer\n<< /Size 6 /Root 1 0 R >>\n"
        b"startxref\n%d\n%%%%EOF" % (tabla, len(salida))
    )


def test_lee_un_pdf_de_verdad(tmp_path):
    ruta = tmp_path / "-resumen.pdf"
    ruta.write_bytes(_pdf(texto("visa_nacion").replace("(", "").replace(")", "")))
    lote = leer_archivo(ruta)
    assert (lote.fuente, lote.archivo, len(lote.movimientos)) == ("visa_nacion", "-resumen.pdf", 3)
    assert all(c.cierra for c in controlar_saldo(lote))


def test_pdf_danado_o_sin_texto(tmp_path):
    ruta = tmp_path / "x.pdf"
    ruta.write_bytes(b"no es un pdf")
    with pytest.raises(ErrorLectura, match="dañado"):
        texto_de_pdf(ruta)
    ruta.write_bytes(_pdf(""))
    with pytest.raises(ErrorLectura, match="escaneo"):
        texto_de_pdf(ruta)
