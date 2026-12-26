import type { Moneda, Subida } from '../api/esquema'

const SIMBOLOS: Record<Moneda, string> = { ARS: '$', USD: 'US$' }

/** `"-480984.00"` → `"-$ 480.984,00"`. Trabaja sobre el texto, sin pasar por `number`. */
export function formatearImporte(importe: string, moneda: Moneda): string {
  const [entero = '', decimales = '00'] = importe.replace('-', '').split('.')
  const signo = importe.startsWith('-') ? '-' : ''
  const miles = entero.replace(/\B(?=(\d{3})+$)/g, '.')
  return `${signo}${SIMBOLOS[moneda]}\u00a0${miles},${decimales}`
}

/** `"2026-12-20"` (o un momento ISO) → `"20/12/2026"`, sin conversión de zona. */
export function formatearFecha(fecha: string): string {
  return fecha.slice(0, 10).split('-').reverse().join('/')
}

export function formatearPeriodo(periodo: Subida['periodo']): string {
  return periodo ? `${formatearFecha(periodo.desde)} al ${formatearFecha(periodo.hasta)}` : '—'
}
