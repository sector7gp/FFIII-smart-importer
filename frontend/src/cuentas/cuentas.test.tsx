import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterEach, expect, test, vi } from 'vitest'
import type { CuentaConfigurada, DatosCuenta } from '../api/esquema'
import { cambiarIdioma } from '../i18n/idioma'
import { configuracionDe } from '../mocks/cuentas'
import { errorApi } from '../mocks/error'
import { server } from '../mocks/server'
import { iniciarSesionMock, usuariosMock } from '../mocks/sesion'
import { renderizar } from '../test/renderizar'
import { empiezaCon, textoDeRegla } from './reglas'

afterEach(() => vi.restoreAllMocks())

const guardada = (clave: string, usuario = 'usuario1') =>
  configuracionDe(usuario).configuradas.find((cuenta) => cuenta.clave === clave)

function datos(cuenta: CuentaConfigurada | undefined): DatosCuenta {
  const { formatos, tarjetas, identificadores, pagos_desde, transferencias } = cuenta!
  return { formatos, tarjetas, identificadores, pagos_desde, transferencias }
}

async function editar(cuenta: string) {
  await userEvent.click(await screen.findByRole('button', { name: `Editar: ${cuenta}` }))
}

const guardar = () => userEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }))

function usuarioNuevo() {
  iniciarSesionMock('usuario3')
  usuariosMock.usuario3!.yo = {
    ...usuariosMock.usuario3!.yo,
    debe_cambiar_password: false,
    tiene_token: true,
  }
}

test.each(['PAGO TARJETA VISA', 'A.B*C (1+1) [x] {2} a|b ^$ \\ fin?', 'Ñandú 50% #1-2 & ~'])(
  '"empieza con" va y vuelve: %s',
  (texto) => {
    const regla = empiezaCon(texto)
    expect(new RegExp(regla, 'i').test(`${texto} y algo más`)).toBe(true)
    expect(new RegExp(regla, 'i').test(`algo ${texto}`)).toBe(false)
    expect(textoDeRegla(regla)).toBe(texto)
  },
)

test.each([
  ['PAGO', null],
  ['^', null],
  ['^PAGO.*VISA', null],
  ['^PAGO$', null],
  ['^(A|B)', null],
  ['^PAGO\\s+VISA', null],
  ['^PAGO\\d', null],
  ['^PAGO\\', null],
  ['^PAGO\\ TARJETA\\-X', 'PAGO TARJETA-X'],
])('regla existente %s', (match, texto) => {
  expect(textoDeRegla(match)).toBe(texto)
})

test('guardar sin tocar nada manda todo igual, también lo que no se ve', async () => {
  iniciarSesionMock('usuario1')
  const cuenta = guardada('galicia_ca')!
  // Una tarjeta en una cuenta sin formatos de tarjeta: no se muestra, pero no se pierde.
  cuenta.tarjetas = ['9999']
  cuenta.pagos_desde = { USD: 'payoneer' }
  cuenta.transferencias.push({ match: '^PAGO\\ CON\\ ESCAPES', cuenta: 'fima' })
  const antes = datos(cuenta)
  let enviado: unknown
  server.events.on('request:start', async ({ request }) => {
    if (request.method === 'PUT') enviado = await request.clone().json()
  })
  renderizar('/cuentas')
  await editar('Caja de ahorro Galicia')
  expect(screen.queryByLabelText(/^Tarjetas/)).not.toBeInTheDocument()
  await guardar()
  expect(await screen.findByText(/lo que ya está para revisar no se recalcula/)).toBeVisible()
  expect(enviado).toEqual(antes)
  server.events.removeAllListeners()
})

test('las reglas escritas a mano se muestran, pero no se editan', async () => {
  iniciarSesionMock('usuario1')
  renderizar('/cuentas')
  await editar('Caja de ahorro Galicia')
  expect(screen.getByText('FIMA (PREMIUM|AHORRO)')).toBeVisible()
  expect(screen.getByText(/no se puede editar/)).toBeVisible()
  expect(screen.getAllByLabelText('La descripción empieza con')).toHaveLength(1)

  await userEvent.click(screen.getByRole('button', { name: 'Agregar regla' }))
  await userEvent.type(screen.getAllByLabelText('La descripción empieza con')[1]!, 'TRANSF. A+B ')
  await userEvent.selectOptions(screen.getAllByLabelText('La otra cuenta es')[1]!, 'mp_cuenta')
  await userEvent.click(screen.getByRole('button', { name: 'Quitar regla: PAGO TARJETA VISA' }))
  await guardar()
  await screen.findByRole('status')
  expect(guardada('galicia_ca')!.transferencias).toEqual([
    { match: 'FIMA (PREMIUM|AHORRO)', cuenta: 'fima' },
    { match: '^TRANSF\\. A\\+B', cuenta: 'mp_cuenta' },
  ])
})

test('una regla escrita a mano se quita con confirmación, y su cuenta se puede quitar', async () => {
  iniciarSesionMock('usuario1')
  const confirmar = vi
    .spyOn(window, 'confirm')
    .mockReturnValueOnce(false)
    .mockReturnValue(true)
  renderizar('/cuentas')
  await editar('Caja de ahorro Galicia')
  const quitar = screen.getByRole('button', { name: 'Quitar regla: FIMA (PREMIUM|AHORRO)' })
  await userEvent.click(quitar)
  expect(confirmar).toHaveBeenCalledWith(expect.stringContaining('FIMA (PREMIUM|AHORRO)'))
  expect(quitar).toBeInTheDocument()
  await userEvent.click(quitar)
  expect(quitar).not.toBeInTheDocument()
  await guardar()
  await userEvent.click(await screen.findByRole('button', { name: 'Quitar: Fondo Fima' }))
  expect(await screen.findByText('Cuenta quitada de la app.')).toBeVisible()
  expect(guardada('galicia_ca')!.transferencias).toEqual([
    { match: '^PAGO TARJETA VISA', cuenta: 'visa_galicia' },
  ])
})

test('las reglas se reordenan sin cambiar su expresión', async () => {
  iniciarSesionMock('usuario1')
  renderizar('/cuentas')
  await editar('Caja de ahorro Galicia')
  expect(screen.getByRole('button', { name: 'Subir regla: PAGO TARJETA VISA' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Bajar regla: FIMA (PREMIUM|AHORRO)' })).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Agregar regla' }))
  await userEvent.type(screen.getAllByLabelText('La descripción empieza con')[1]!, 'FIMA')
  await userEvent.selectOptions(screen.getAllByLabelText('La otra cuenta es')[1]!, 'mp_ahorro')
  await userEvent.click(screen.getByRole('button', { name: 'Subir regla: FIMA' }))
  await userEvent.click(screen.getByRole('button', { name: 'Bajar regla: PAGO TARJETA VISA' }))
  await guardar()
  await screen.findByRole('status')
  expect(guardada('galicia_ca')!.transferencias).toEqual([
    { match: '^FIMA', cuenta: 'mp_ahorro' },
    { match: '^PAGO TARJETA VISA', cuenta: 'visa_galicia' },
    { match: 'FIMA (PREMIUM|AHORRO)', cuenta: 'fima' },
  ])
})

test('los formatos se traducen; uno desconocido usa el nombre de la API', async () => {
  iniciarSesionMock('usuario1')
  cambiarIdioma('en')
  server.use(
    http.get('/api/configuracion/cuentas', () =>
      HttpResponse.json({
        ...configuracionDe('usuario1'),
        formatos: [
          { formato: 'visa_galicia_v2', nombre: 'Visa Galicia, desde mayo (PDF)', tarjeta: true },
          { formato: 'banco_x', nombre: 'Banco X (CSV)', tarjeta: false },
        ],
      }),
    ),
  )
  renderizar('/cuentas')
  expect(await screen.findByRole('row', { name: /^Visa Galicia/ })).toHaveTextContent(
    'Visa Galicia, from May 2026 (PDF)',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Edit: Visa Galicia' }))
  expect(screen.getByLabelText('Visa Galicia, from May 2026 (PDF)')).toBeChecked()
  expect(screen.getByLabelText('Banco X (CSV)')).not.toBeChecked()
})

test('las tarjetas y con qué se pagan aparecen solo con un formato de tarjeta', async () => {
  usuarioNuevo()
  renderizar('/cuentas')
  expect(await screen.findByText(/Todavía no agregaste cuentas/)).toBeVisible()
  await userEvent.selectOptions(screen.getByLabelText(/Agregar una cuenta/), '302')
  await userEvent.click(screen.getByRole('button', { name: 'Configurar' }))
  expect(screen.queryByLabelText(/^Tarjetas/)).not.toBeInTheDocument()
  await userEvent.click(screen.getByLabelText('Visa Nación (PDF)'))
  await userEvent.type(screen.getByLabelText(/^Tarjetas/), '0123, 4567')
  expect(screen.getByLabelText('Pagos en ARS')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Agregar cuenta' }))

  expect(await screen.findByText('Cuenta agregada.')).toBeVisible()
  expect(screen.getByRole('row', { name: /Tarjeta Visa/ })).toHaveTextContent('Visa Nación (PDF)')
  expect(guardada('tarjeta_visa', 'usuario3')!.tarjetas).toEqual(['0123', '4567'])
  expect(screen.queryByRole('option', { name: /Tarjeta Visa/ })).not.toBeInTheDocument()

  // Ya puede subir archivos.
  await userEvent.click(screen.getByRole('link', { name: 'Subir' }))
  expect(await screen.findByLabelText(/Arrastrá los extractos/)).toBeInTheDocument()
})

test('sin cuentas, Subir lleva a Mis cuentas', async () => {
  usuarioNuevo()
  renderizar('/subir')
  await userEvent.click(await screen.findByRole('link', { name: 'Configurar mis cuentas' }))
  expect(await screen.findByRole('heading', { name: 'Mis cuentas' })).toBeVisible()
})

test.each([
  ['es', /^Tarjetas/, 'Guardar cambios', 'Van los últimos 4 dígitos de cada tarjeta.'],
  ['en', /^Cards/, 'Save changes', 'Enter the last 4 digits of each card.'],
] as const)('un dato inválido se marca al lado del campo, %s', async (idioma, campo, boton, mensaje) => {
  iniciarSesionMock('usuario1')
  cambiarIdioma(idioma)
  renderizar('/cuentas')
  await userEvent.click(await screen.findByRole('button', { name: /(Editar|Edit): Visa Galicia/ }))
  await userEvent.type(screen.getByLabelText(campo), ', 12')
  await userEvent.click(screen.getByRole('button', { name: boton }))
  await waitFor(() =>
    expect(screen.getByLabelText(campo)).toHaveAccessibleDescription(
      expect.stringContaining(mensaje),
    ),
  )
  expect(screen.getAllByRole('alert')).toHaveLength(1)
  expect(guardada('visa_galicia')!.tarjetas).toEqual(['1234'])
})

test('un error en un elemento de una lista va en su campo; los demás, junto al botón', async () => {
  iniciarSesionMock('usuario1')
  const responder = (campos: Record<string, string>) =>
    server.use(
      http.put('/api/configuracion/cuentas/:clave', () =>
        errorApi(422, 'validacion', 'Hay datos inválidos.', { campos }),
      ),
    )
  renderizar('/cuentas')
  await editar('Caja de ahorro Galicia')
  responder({ 'transferencias.0.match': 'El valor no es válido.' })
  await guardar()
  expect(
    await screen.findByRole('group', {
      name: 'Transferencias a otras cuentas tuyas',
      description: /El valor no es válido/,
    }),
  ).toBeVisible()
  // `tarjetas` no está a la vista en esta cuenta.
  responder({ tarjetas: 'Van los últimos 4 dígitos.' })
  await guardar()
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('últimos 4 dígitos'))
})

test('una cuenta en uso no se quita: se ofrece dejarla sin formatos', async () => {
  iniciarSesionMock('usuario1')
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  const antes = datos(guardada('visa_galicia'))
  renderizar('/cuentas')
  const fila = await screen.findByRole('row', { name: /^Visa Galicia/ })
  await userEvent.click(within(fila).getByRole('button', { name: 'Quitar: Visa Galicia' }))
  expect(await within(fila).findByRole('alert')).toHaveTextContent('tiene archivos subidos')
  await userEvent.click(within(fila).getByRole('button', { name: 'Dejarla sin formatos' }))
  await waitFor(() => expect(fila).toHaveTextContent('No recibe archivos'))
  expect(datos(guardada('visa_galicia'))).toEqual({ ...antes, formatos: [] })
})

test('quitar pide confirmación, y la cuenta vuelve a estar disponible', async () => {
  iniciarSesionMock('usuario1')
  vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
  renderizar('/cuentas')
  const quitar = await screen.findByRole('button', { name: 'Quitar: Payoneer' })
  await userEvent.click(quitar)
  expect(guardada('payoneer')).toBeDefined()
  await userEvent.click(quitar)
  expect(await screen.findByText('Cuenta quitada de la app.')).toBeVisible()
  expect(await screen.findByRole('option', { name: 'Payoneer (USD)' })).toBeInTheDocument()
})

test('editar dos veces seguidas parte de lo último guardado', async () => {
  iniciarSesionMock('usuario1')
  renderizar('/cuentas')
  await editar('Mercado Pago')
  await userEvent.type(screen.getByLabelText(/^Identificadores/), 'alias.ficticio')
  await guardar()
  await editar('Mercado Pago')
  expect(screen.getByLabelText(/^Identificadores/)).toHaveValue('alias.ficticio')
})
