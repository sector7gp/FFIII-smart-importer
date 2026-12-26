"""Visa Galicia, formato viejo."""

from ff3imp.lectores._visa_clasica import VisaClasica


class VisaGaliciaV1(VisaClasica):
    formato = "visa_galicia_v1"
    cuit_banco = "30500001735"
