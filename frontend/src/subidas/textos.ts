import type { EstadoSubida } from '../api/esquema'

export const ESTADOS: Record<EstadoSubida, string> = {
  detectando: 'Leyendo el archivo…',
  requiere_cuenta: 'Falta elegir la cuenta',
  listo_para_revisar: 'Listo para revisar',
  cargando: 'Cargando en Firefly…',
  cargado: 'Cargado',
  rechazado: 'Rechazado',
}

const FORMATOS: Record<string, string> = {
  visa_galicia_v1: 'Visa Galicia (formato viejo)',
  visa_galicia_v2: 'Visa Galicia',
  visa_nacion: 'Visa Nación',
  mp_mastercard_pdf: 'Mastercard Mercado Pago',
  galicia_xlsx: 'Banco Galicia',
  bna_csv: 'Banco Nación',
  mp_csv: 'Mercado Pago',
  payoneer_csv: 'Payoneer',
}

export function nombreFormato(formato: string | null): string {
  return formato === null ? '—' : (FORMATOS[formato] ?? formato)
}
