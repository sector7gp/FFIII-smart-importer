import { expect, test } from 'vitest'
import { formatearFecha, formatearImporte, formatearMomento } from './formato'

test.each([
  ['-480984.00', 'ARS', '-$\u00a0480.984,00'],
  ['1234567.89', 'USD', 'US$\u00a01.234.567,89'],
  ['0.00', 'ARS', '$\u00a00,00'],
  ['999.50', 'ARS', '$\u00a0999,50'],
  ['12345678901234567.89', 'ARS', '$\u00a012.345.678.901.234.567,89'],
] as const)('importe %s %s', (importe, moneda, esperado) => {
  expect(formatearImporte(importe, moneda)).toBe(esperado)
})

test('fechas y momentos conservan el día', () => {
  expect(formatearFecha('2026-12-01')).toBe('01/12/2026')
  expect(formatearFecha('2026-12-19T23:30:00-03:00')).toBe('19/12/2026')
  expect(formatearMomento('2026-12-19T23:30:00-03:00')).toBe('19/12/2026 23:30')
})
