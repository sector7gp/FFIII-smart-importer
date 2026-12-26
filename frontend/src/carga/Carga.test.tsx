import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, http, HttpResponse } from 'msw'
import { beforeEach, expect, test, vi } from 'vitest'
import { errorApi } from '../mocks/error'
import { server } from '../mocks/server'
import { iniciarSesionMock } from '../mocks/sesion'
import { guardarSubidaMock, subidasDe } from '../mocks/subidas'
import { renderizar } from '../test/renderizar'

beforeEach(() => iniciarSesionMock('usuario1'))

const boton = (name: string) => screen.findByRole('button', { name })

/** Sube un archivo y entra a revisarlo. */
async function revisar(archivo = 'visa_dic.pdf') {
  const queryClient = renderizar('/subir')
  await userEvent.upload(
    await screen.findByLabelText(/Arrastrá los extractos/),
    new File(['contenido'], archivo),
  )
  await userEvent.click(await screen.findByRole('link', { name: `Revisar ${archivo}` }))
  await boton('Cargar en Firefly')
  /** Adelanta la próxima consulta del estado, que sola tarda 2 segundos. */
  return () => queryClient.invalidateQueries({ queryKey: ['plan'] })
}

/** Cuenta los pedidos de carga sin cambiar la respuesta del mock. */
function espiarCargas() {
  const espia = vi.fn()
  server.use(http.post('/api/subidas/:id/cargar', () => espia()))
  return espia
}

test('pide confirmación con lo que se va a cargar, y Cancelar no carga nada', async () => {
  const cargas = espiarCargas()
  await revisar()
  await userEvent.click(await boton('Cargar en Firefly'))
  const panel = screen.getByRole('region', { name: '¿Cargar 6 movimientos en Firefly?' })
  expect(panel).toHaveTextContent('Van a la cuenta Visa Galicia.')
  expect(panel).toHaveTextContent('Hay 1 sin categoría: se carga igual.')

  // Un Enter de más cae en Cancelar.
  expect(screen.getByRole('button', { name: 'Cancelar' })).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(await boton('Cargar en Firefly')).toBeVisible()
  expect(cargas).not.toHaveBeenCalled()
})

test('carga, sigue el estado solo y muestra el resultado', async () => {
  const cargas = espiarCargas()
  await revisar()
  await userEvent.click(await boton('Cargar en Firefly'))
  await userEvent.click(await boton('Sí, cargar'))
  expect(await screen.findByText(/Cargando en Firefly…/)).toBeVisible()
  expect(screen.queryByRole('button', { name: /Excluir/ })).not.toBeInTheDocument()

  const resultado = await screen.findByRole(
    'region',
    { name: 'Cargado en Firefly' },
    { timeout: 4000 },
  )
  expect(resultado).toHaveTextContent('Cargados: 6.')
  expect(resultado).toHaveTextContent('Salteados (duplicados y excluidos): 2. Con error: 0.')
  expect(resultado).toHaveTextContent('Último intento: 20/12/2026 10:32')
  expect(screen.queryByRole('button', { name: /argar/ })).not.toBeInTheDocument()
  expect(cargas).toHaveBeenCalledTimes(1)
})

test('con errores, los detalla y permite reintentar solo lo que falta', async () => {
  const consultar = await revisar('visa_error.pdf')
  await userEvent.click(await boton('Cargar en Firefly'))
  await userEvent.click(await boton('Sí, cargar'))
  await screen.findByText(/Cargando en Firefly…/)
  await consultar()

  const resultado = await screen.findByRole('region', { name: 'La carga no se completó' })
  expect(resultado).toHaveTextContent('Cargados: 5.')
  expect(within(resultado).getAllByRole('listitem')[0]).toHaveTextContent(
    '14/12/2026 TIENDA EJEMPLO (-$ 12.500,00): Firefly no respondió.',
  )

  await userEvent.click(await boton('Reintentar la carga'))
  expect(
    screen.getByRole('region', { name: '¿Cargar 1 movimiento en Firefly?' }),
  ).toBeVisible()
  await userEvent.click(await boton('Sí, cargar'))
  await screen.findByText(/Cargando en Firefly…/)
  await consultar()
  expect(await screen.findByRole('region', { name: 'Cargado en Firefly' })).toHaveTextContent(
    'Cargados: 6.',
  )
})

test('no deja confirmar mientras se guarda una corrección', async () => {
  let guardar = () => {}
  const guardada = new Promise<void>((resolve) => (guardar = resolve))
  await revisar()
  await waitFor(() => expect(screen.getByLabelText('Categoría de TIENDA EJEMPLO')).toBeEnabled())
  server.use(
    http.patch('/api/subidas/:id/movimientos/:mid', async () => {
      await guardada
    }),
  )
  await userEvent.click(await boton('Cargar en Firefly'))
  await userEvent.selectOptions(screen.getByLabelText('Categoría de TIENDA EJEMPLO'), 'Salud')
  expect(await screen.findByText('Guardando correcciones…')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Sí, cargar' })).toBeDisabled()
  guardar()
  await waitFor(() => expect(screen.getByRole('button', { name: 'Sí, cargar' })).toBeEnabled())
  expect(screen.queryByText(/sin categoría: se/)).not.toBeInTheDocument()
})

test('si no se puede iniciar, muestra el motivo', async () => {
  server.use(
    http.post('/api/subidas/:id/cargar', () =>
      errorApi(409, 'estado_invalido', 'Ya hay una carga en curso.'),
    ),
  )
  await revisar()
  await userEvent.click(await boton('Cargar en Firefly'))
  await userEvent.click(await boton('Sí, cargar'))
  expect(await screen.findByRole('alert')).toHaveTextContent('Ya hay una carga en curso.')
})

test('un doble clic no manda dos cargas', async () => {
  const cargas = vi.fn()
  server.use(
    http.post('/api/subidas/:id/cargar', async () => {
      cargas()
      await delay(100)
      return HttpResponse.error()
    }),
  )
  await revisar()
  await userEvent.click(await boton('Cargar en Firefly'))
  await userEvent.dblClick(await boton('Sí, cargar'))
  expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo conectar')
  expect(cargas).toHaveBeenCalledTimes(1)
})

test('sin movimientos nuevos no ofrece cargar', async () => {
  await revisar()
  for (const nombre of [/SU PAGO/, /OSDE/, /SUPERMERCADO/, /TIENDA/, /SERVICIO/]) {
    await userEvent.click(
      screen.getByRole('button', { name: new RegExp(`Excluir ${nombre.source}`) }),
    )
  }
  expect(await screen.findByText('No hay movimientos nuevos para cargar.')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Cargar en Firefly' })).not.toBeInTheDocument()
})

test('una posible transferencia no se carga hasta definirla', async () => {
  await revisar('visa_pago.pdf')
  const pago = screen.getByRole('row', { name: /SU PAGO EN PESOS/ })
  expect(pago).toHaveTextContent('Posible transferencia')
  await userEvent.click(await boton('Cargar en Firefly'))
  const panel = screen.getByRole('region', { name: '¿Cargar 5 movimientos en Firefly?' })
  expect(panel).toHaveTextContent('Hay 1 posible transferencia sin definir: no se va a cargar.')

  await userEvent.click(await boton('No es transferencia: SU PAGO EN PESOS'))
  expect(
    await screen.findByRole('region', { name: '¿Cargar 6 movimientos en Firefly?' }),
  ).toHaveTextContent('Hay 2 sin categoría')
  expect(pago).not.toHaveTextContent('Posible transferencia')
})

test('muestra los lotes con su tag', async () => {
  const consultar = await revisar()
  await userEvent.click(await boton('Cargar en Firefly'))
  await userEvent.click(await boton('Sí, cargar'))
  await screen.findByText(/Cargando en Firefly…/)
  await consultar()
  expect(await screen.findByRole('region', { name: 'Cargado en Firefly' })).toHaveTextContent(
    'ff3imp:2026-12-20T10-32-lote-001: 6 movimientos',
  )
})

test('una carga deshecha no se muestra como fallida y se puede volver a cargar', async () => {
  await revisar()
  const [subida] = subidasDe('usuario1')
  guardarSubidaMock('usuario1', {
    ...subida!,
    resultado: {
      finalizado: '2026-12-20T10:32:40-03:00',
      cargados: 0,
      salteados: 2,
      errores: [],
      lotes: [
        {
          lote_id: '2026-12-20T10-32-lote-001',
          creado: '2026-12-20T10:32:31-03:00',
          cargados: 6,
          revertido: '2026-12-20T11:00:00-03:00',
        },
      ],
    },
  })
  await userEvent.click(screen.getByRole('link', { name: 'Subir' }))
  expect(await screen.findByText(/La carga se deshizo. Entrá a Revisar/)).toBeVisible()
  await userEvent.click(screen.getByRole('link', { name: 'Revisar visa_dic.pdf' }))
  expect(await screen.findByRole('region', { name: 'La carga se deshizo' })).toHaveTextContent(
    'deshecho el 20/12/2026 11:00',
  )
  expect(await boton('Cargar en Firefly')).toBeVisible()
})
