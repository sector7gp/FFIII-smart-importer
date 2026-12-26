"""Visa Banco Nación."""

from ff3imp.lectores._visa_clasica import VisaClasica


class VisaNacion(VisaClasica):
    formato = "visa_nacion"
    cuit_banco = "30500010912"
