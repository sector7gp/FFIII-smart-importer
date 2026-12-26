import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { beforeEach, expect, test, vi } from 'vitest'
import { errorApi } from '../mocks/error'
import { server } from '../mocks/server'
import { iniciarSesionMock } from '../mocks/sesion'
import { renderizar } from '../test/renderizar'

beforeEach(() => iniciarSesionMock('usuario1'))

const archivo = (nombre: string) => new File(['contenido'], nombre)
const zona = () => screen.findByLabelText(/Arrastrá los extractos/)
const fila = (nombre: string) => screen.findByRole('row', { name: new RegExp(nombre) })

async function subir(...nombres: string[]) {
  await userEvent.upload(await zona(), nombres.map(archivo))
}

test('sin pendientes lo indica, y no lista lo ya cargado', async () => {
  renderizar('/subir')
  expect(await screen.findByText('No hay extractos pendientes de cargar.')).toBeVisible()
  expect(screen.queryByText('resumen_visa_oct_2026.pdf')).not.toBeInTheDocument()
})

test('muestra lo detectado en cada archivo', async () => {
  renderizar('/subir')
  await subir('visa_dic.pdf', 'resumen_nacion.pdf', 'visa_no_cierra.pdf', 'foto.pdf')

  const lista = await fila('visa_dic.pdf')
  expect(lista).toHaveTextContent('20/11/2026 al 17/12/2026')
  expect(lista).toHaveTextContent('ARS: cierra')
  expect(lista).toHaveTextContent('Listo para revisar')
  await waitFor(() => expect(within(lista).getAllByRole('cell')[1]).toHaveTextContent('Visa Galicia'))

  expect(await fila('resumen_nacion.pdf')).toHaveTextContent(
    'Este archivo es de la cuenta visa_nacion del otro usuario.',
  )
  expect(await fila('visa_no_cierra.pdf')).toHaveTextContent('no cierra, diferencia de $ 1.500,00')
  expect(await fila('foto.pdf')).toHaveTextContent('Formato no reconocido.')
})

test('se pueden soltar archivos', async () => {
  renderizar('/subir')
  fireEvent.drop(await zona(), { dataTransfer: { files: [archivo('visa_dic.pdf')] } })
  expect(await fila('visa_dic.pdf')).toBeVisible()
})

test('avisa si el archivo ya se había subido', async () => {
  renderizar('/subir')
  await subir('resumen_visa_oct_2026.pdf')
  expect(await fila('resumen_visa_oct_2026.pdf')).toHaveTextContent(
    'Ya lo habías subido el 25/10/2026 (Cargado). Lo ya cargado va a salir como duplicado.',
  )
})

test('permite elegir la cuenta cuando no se detectó', async () => {
  renderizar('/subir')
  await subir('movimientos.csv')
  const selector = await screen.findByLabelText('Cuenta de movimientos.csv')
  await userEvent.selectOptions(
    selector,
    await screen.findByRole('option', { name: 'Mercado Pago' }),
  )
  await userEvent.click(screen.getByRole('button', { name: 'Asignar' }))
  await waitFor(async () =>
    expect(await fila('movimientos.csv')).toHaveTextContent('Listo para revisar'),
  )
  expect(screen.queryByRole('button', { name: 'Asignar' })).not.toBeInTheDocument()
})

test('si la cuenta no coincide muestra el motivo y deja elegir de nuevo', async () => {
  server.use(
    http.post('/api/subidas/:id/cuenta', () =>
      errorApi(409, 'cuenta_no_coincide', 'El archivo no corresponde a la cuenta elegida.'),
    ),
  )
  renderizar('/subir')
  await subir('movimientos.csv')
  await userEvent.selectOptions(
    await screen.findByLabelText('Cuenta de movimientos.csv'),
    'mp_cuenta',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Asignar' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('no corresponde a la cuenta elegida')
  expect(screen.getByLabelText('Cuenta de movimientos.csv')).toBeEnabled()
})

test('descartar pide confirmación', async () => {
  const confirmar = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
  renderizar('/subir')
  await subir('visa_dic.pdf')
  const boton = await screen.findByRole('button', { name: 'Descartar visa_dic.pdf' })
  await userEvent.click(boton)
  expect(await fila('visa_dic.pdf')).toBeVisible()
  await userEvent.click(boton)
  expect(await screen.findByText('No hay extractos pendientes de cargar.')).toBeVisible()
  expect(confirmar).toHaveBeenCalledTimes(2)
  confirmar.mockRestore()
})

test('muestra el error si la API rechaza la subida', async () => {
  server.use(
    http.post('/api/subidas', () =>
      errorApi(413, 'archivo_muy_grande', 'visa_dic.pdf supera los 20 MB.'),
    ),
  )
  renderizar('/subir')
  await subir('visa_dic.pdf')
  expect(await screen.findByRole('alert')).toHaveTextContent('visa_dic.pdf supera los 20 MB.')
})

test('si falla la lista, permite reintentar', async () => {
  server.use(http.get('/api/subidas', () => HttpResponse.error(), { once: true }))
  renderizar('/subir')
  await userEvent.click(await screen.findByRole('button', { name: 'Reintentar' }))
  expect(await screen.findByText('No hay extractos pendientes de cargar.')).toBeVisible()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('si se pasan de los límites, avisa y no manda nada', async () => {
  const enviado = vi.fn()
  server.use(http.post('/api/subidas', enviado))
  renderizar('/subir')
  await subir(...Array.from({ length: 21 }, (_, i) => `visa_${i}.pdf`))
  expect(await screen.findByRole('alert')).toHaveTextContent('hasta 20 archivos de 20 MB')
  expect(enviado).not.toHaveBeenCalled()
})
