import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, expect, test } from 'vitest'
import { errorApi } from '../mocks/error'
import { server } from '../mocks/server'
import { iniciarSesionMock } from '../mocks/sesion'
import { renderizar } from '../test/renderizar'

beforeEach(() => iniciarSesionMock('usuario1'))

const fila = (nombre: string) => screen.findByRole('row', { name: new RegExp(nombre) })
const cantidadFilas = () => screen.getAllByRole('row').length - 1
const dato = (nombre: string) =>
  screen.getByText(nombre, { selector: 'dt' }).nextElementSibling as HTMLElement

/** Sube un archivo y entra a revisarlo. */
async function revisar() {
  renderizar('/subir')
  await userEvent.upload(
    await screen.findByLabelText(/Arrastrá los extractos/),
    new File(['contenido'], 'visa_dic.pdf'),
  )
  await userEvent.click(await screen.findByRole('link', { name: 'Revisar visa_dic.pdf' }))
  await fila('TIENDA EJEMPLO')
  await waitFor(() => expect(screen.getByLabelText('Categoría de TIENDA EJEMPLO')).toBeEnabled())
}

test('muestra el resumen y los movimientos', async () => {
  await revisar()
  expect(dato('Nuevos')).toHaveTextContent('6')
  expect(dato('Sin categoría')).toHaveTextContent('1')
  expect(dato('Nuevos en USD')).toHaveTextContent('Salidas -US$ 6,77')
  expect(dato('Nuevos en ARS')).toHaveTextContent('Entradas $ 350.000,00Salidas -$ 513.684,02')

  const osde = await fila('OSDE')
  expect(osde).toHaveTextContent('25/11/2026')
  expect(osde).toHaveTextContent('Regla')
  expect(within(osde).getByText(/480\.984,00/)).toHaveClass('negativo')
  expect(within(osde).getByRole('combobox')).toHaveDisplayValue('Salud')

  const pago = await fila('SU PAGO EN PESOS')
  expect(within(pago).getByRole('combobox')).toHaveDisplayValue('Caja de ahorro Galicia')
  expect(within(pago).getByText(/350\.000,00/)).not.toHaveClass('negativo')
  expect(await fila('TIENDA EJEMPLO')).toHaveTextContent('Cuota 05/12')
})

test('un duplicado no se puede corregir', async () => {
  await revisar()
  const duplicado = await fila('MERPAGO')
  expect(duplicado).toHaveTextContent('Movilidad')
  expect(within(duplicado).queryByRole('combobox')).not.toBeInTheDocument()
  expect(within(duplicado).queryByRole('button')).not.toBeInTheDocument()
})

test('el ajuste por dólares no se puede tocar y sigue a los consumos en dólares', async () => {
  await revisar()
  const ajuste = await fila('Ajuste consumos en dólar')
  expect(ajuste).toHaveTextContent('Automático')
  expect(within(ajuste).queryByRole('combobox')).not.toBeInTheDocument()
  expect(within(ajuste).queryByRole('button')).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Excluir SERVICIO WEB EJEMPLO' }))
  await waitFor(() =>
    expect(screen.queryByRole('row', { name: /Ajuste consumos/ })).not.toBeInTheDocument(),
  )
  const incluir = screen.getByRole('button', { name: 'Incluir SERVICIO WEB EJEMPLO' })
  await waitFor(() => expect(incluir).toBeEnabled())
  await userEvent.click(incluir)
  expect(await fila('Ajuste consumos en dólar')).toBeVisible()
})

test.each([
  ['Todos', 8],
  ['Nuevos', 6],
  ['Duplicados', 1],
  ['Excluidos', 1],
  ['Sin categoría', 1],
])('filtro %s', async (nombre, cantidad) => {
  await revisar()
  await userEvent.click(screen.getByRole('button', { name: nombre }))
  expect(screen.getByRole('button', { name: nombre })).toHaveAttribute('aria-pressed', 'true')
  expect(cantidadFilas()).toBe(cantidad)
})

test('al elegir una categoría se guarda y se actualiza el resumen', async () => {
  await revisar()
  await userEvent.click(screen.getByRole('button', { name: 'Sin categoría' }))
  await userEvent.selectOptions(screen.getByLabelText('Categoría de TIENDA EJEMPLO'), 'Servicios')
  expect(await screen.findByText('No hay movimientos con este filtro.')).toBeVisible()
  expect(dato('Sin categoría')).toHaveTextContent('0')

  await userEvent.click(screen.getByRole('button', { name: 'Todos' }))
  const tienda = await fila('TIENDA EJEMPLO')
  expect(within(tienda).getByRole('combobox')).toHaveDisplayValue('Servicios')
  expect(tienda).toHaveTextContent('Manual')
})

test('se puede sacar la categoría', async () => {
  await revisar()
  await userEvent.selectOptions(screen.getByLabelText(/Categoría de OSDE/), 'Sin categoría')
  await waitFor(() => expect(dato('Sin categoría')).toHaveTextContent('2'))
})

test('marcar como transferencia y deshacerla', async () => {
  await revisar()
  const selector = () => screen.getByLabelText('Categoría de TIENDA EJEMPLO')
  // La cuenta de la propia subida no puede ser la contraparte.
  expect(within(selector()).queryByRole('option', { name: 'Visa Galicia' })).toBeNull()

  await userEvent.selectOptions(selector(), 'Fondo Fima')
  await waitFor(() => expect(dato('Transferencias')).toHaveTextContent('2'))
  expect(dato('Sin categoría')).toHaveTextContent('0')
  expect(selector()).toHaveDisplayValue('Fondo Fima')
  await waitFor(() => expect(selector()).toBeEnabled())

  await userEvent.selectOptions(selector(), 'No es transferencia')
  await waitFor(() => expect(dato('Transferencias')).toHaveTextContent('1'))
  expect(selector()).toHaveDisplayValue('Sin categoría')
})

test('confirmar una categoría de Haiku', async () => {
  await revisar()
  expect(screen.getAllByRole('button', { name: /Confirmar/ })).toHaveLength(1)
  await userEvent.click(
    screen.getByRole('button', { name: 'Confirmar categoría de SUPERMERCADO EJEMPLO' }),
  )
  await waitFor(async () => expect(await fila('SUPERMERCADO')).toHaveTextContent('Manual'))
  expect(screen.getByLabelText(/Categoría de SUPERMERCADO/)).toHaveDisplayValue('Supermercado')
  expect(screen.queryByRole('button', { name: /Confirmar/ })).not.toBeInTheDocument()
})

test('excluir y volver a incluir una fila', async () => {
  await revisar()
  await userEvent.click(screen.getByRole('button', { name: 'Excluir TIENDA EJEMPLO' }))
  const incluir = await screen.findByRole('button', { name: 'Incluir TIENDA EJEMPLO' })
  expect(dato('Excluidos')).toHaveTextContent('2')
  await waitFor(() => expect(incluir).toBeEnabled())
  await userEvent.click(incluir)
  expect(await screen.findByRole('button', { name: 'Excluir TIENDA EJEMPLO' })).toBeVisible()
  expect(dato('Excluidos')).toHaveTextContent('1')
})

test('si la corrección falla, avisa y vuelve lo que había', async () => {
  server.use(
    http.patch('/api/subidas/:id/movimientos/:mid', () =>
      errorApi(422, 'validacion', 'Hay datos inválidos.', {
        campos: { categoria: 'La categoría no existe en Firefly.' },
      }),
    ),
  )
  await revisar()
  await userEvent.selectOptions(screen.getByLabelText(/Categoría de OSDE/), 'Banco')
  expect(await screen.findByRole('alert')).toHaveTextContent('La categoría no existe en Firefly.')
  expect(screen.getByLabelText(/Categoría de OSDE/)).toHaveDisplayValue('Salud')
})

test('una subida ya cargada es de solo lectura', async () => {
  renderizar('/revisar/s_80')
  expect(await fila('OSDE')).toHaveTextContent('Cargado')
  expect(screen.getByRole('heading', { name: 'Movimientos cargados' })).toBeVisible()
  expect(screen.getByRole('button', { name: 'Cargados' })).toBeVisible()
  expect(await fila('SU PAGO')).toHaveTextContent('Transferencia: Caja de ahorro Galicia')
  expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Excluir|Incluir|Confirmar/ })).not.toBeInTheDocument()
})

test('si Firefly falla, avisa y permite reintentar', async () => {
  server.use(
    http.get(
      '/api/subidas/:id/plan',
      () => errorApi(502, 'firefly_error', 'Firefly no responde.'),
      { once: true },
    ),
  )
  renderizar('/revisar/s_80')
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
  expect(await screen.findByRole('alert')).toHaveTextContent('Firefly no responde.')
  await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
  expect(await fila('OSDE')).toBeVisible()
})

test('sin categorías, avisa y no deja cambiarlas', async () => {
  renderizar('/subir')
  server.use(http.get('/api/categorias', () => HttpResponse.error()))
  await userEvent.upload(
    await screen.findByLabelText(/Arrastrá los extractos/),
    new File(['contenido'], 'visa_dic.pdf'),
  )
  await userEvent.click(await screen.findByRole('link', { name: 'Revisar visa_dic.pdf' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('No se pudieron leer las categorías')
  expect(screen.getByLabelText(/Categoría de OSDE/)).toBeDisabled()
  expect(screen.getByLabelText(/Categoría de OSDE/)).toHaveDisplayValue('Salud')
})
