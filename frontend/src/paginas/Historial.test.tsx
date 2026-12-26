import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, expect, test } from 'vitest'
import { errorApi } from '../mocks/error'
import { server } from '../mocks/server'
import { iniciarSesionMock } from '../mocks/sesion'
import { renderizar } from '../test/renderizar'

beforeEach(() => iniciarSesionMock('usuario1'))

const fila = (nombre: string) => screen.findByRole('row', { name: new RegExp(nombre) })

test('muestra una subida cargada y entra a su detalle', async () => {
  renderizar('/historial')
  const cargada = await fila('resumen_visa_oct_2026.pdf')
  expect(cargada).toHaveTextContent('25/10/2026 09:30')
  expect(cargada).toHaveTextContent('25/09/2026 al 22/10/2026')
  expect(cargada).toHaveTextContent('Cargados: 11')
  expect(cargada).toHaveTextContent('Salteados: 1')
  expect(cargada).toHaveTextContent('$ 240.000,00')
  expect(cargada).toHaveTextContent('-$ 275.000,00')
  await waitFor(() => expect(cargada).toHaveTextContent('Visa Galicia'))

  await userEvent.click(screen.getByRole('link', { name: 'Ver resumen_visa_oct_2026.pdf' }))
  expect(await screen.findByRole('heading', { name: 'Movimientos cargados' })).toBeVisible()
  await userEvent.click(screen.getByRole('link', { name: 'Volver al Historial' }))
  expect(await fila('resumen_visa_oct_2026.pdf')).toBeVisible()
})

test('incluye las que no se cargaron, con lo que se puede hacer', async () => {
  renderizar('/subir')
  await userEvent.upload(
    await screen.findByLabelText(/Arrastrá los extractos/),
    ['visa_dic.pdf', 'movimientos.csv', 'resumen_nacion.pdf'].map((n) => new File(['x'], n)),
  )
  await fila('visa_dic.pdf')
  await userEvent.click(screen.getByRole('link', { name: 'Historial' }))

  expect(await screen.findByRole('link', { name: 'Revisar visa_dic.pdf' })).toBeVisible()
  expect(screen.getByRole('link', { name: 'Elegir la cuenta de movimientos.csv' })).toBeVisible()
  const rechazada = await fila('resumen_nacion.pdf')
  expect(rechazada).toHaveTextContent('Rechazado')
  expect(rechazada).toHaveTextContent('del otro usuario')
  expect(screen.queryByRole('link', { name: /resumen_nacion/ })).not.toBeInTheDocument()
})

test('sin subidas invita a subir la primera', async () => {
  server.use(http.get('/api/subidas', () => HttpResponse.json({ subidas: [] })))
  renderizar('/historial')
  expect(await screen.findByRole('link', { name: 'Subir el primero' })).toBeVisible()
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
})

test('si falla, avisa y permite reintentar', async () => {
  server.use(
    http.get('/api/subidas', () => errorApi(500, 'interno', 'Error inesperado.'), { once: true }),
  )
  renderizar('/historial')
  expect(await screen.findByRole('alert')).toHaveTextContent('Error inesperado.')
  await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
  expect(await fila('resumen_visa_oct_2026.pdf')).toBeVisible()
})

test('muestra los lotes de cada carga y cuáles se deshicieron', async () => {
  iniciarSesionMock('usuario1')
  renderizar('/historial')
  const cargada = await screen.findByRole('row', { name: /resumen_visa_oct_2026.pdf/ })
  expect(cargada).toHaveTextContent('Lote 2026-10-25T09-33-lote-001 (deshecho)')
  expect(cargada).toHaveTextContent('Lote 2026-10-25T09-41-lote-001')
})
