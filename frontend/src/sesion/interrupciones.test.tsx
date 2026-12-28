import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test } from 'vitest'
import { server } from '../mocks/server'
import { cerrarSesionMock, iniciarSesionMock, usuariosMock } from '../mocks/sesion'
import { renderizar } from '../test/renderizar'

// Con la app abierta, cualquier pedido puede responder que hay que hacer otra cosa antes.

const titulo = (name: string) => screen.findByRole('heading', { name })
const abrir = (name: string) => userEvent.click(screen.getByRole('link', { name }))

const ACCIONES = {
  'abrir Historial': { ruta: '/perfil', listo: 'Mi perfil', hacer: () => abrir('Historial') },
  'abrir Mis cuentas': { ruta: '/perfil', listo: 'Mi perfil', hacer: () => abrir('Mis cuentas') },
  'subir un archivo': {
    ruta: '/subir',
    listo: 'Subir extractos',
    hacer: async () =>
      userEvent.upload(
        await screen.findByLabelText(/Arrastrá los extractos/),
        new File(['x'], 'resumen_ficticio.pdf', { type: 'application/pdf' }),
      ),
  },
  'guardar una cuenta': {
    ruta: '/cuentas',
    listo: 'Mis cuentas',
    hacer: async () => {
      await userEvent.click(await screen.findByRole('button', { name: 'Editar: Visa Nación' }))
      cambio()
      await userEvent.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    },
  },
}
type Accion = keyof typeof ACCIONES
const TODAS = Object.keys(ACCIONES) as Accion[]

/** Lo que pasa en el servidor justo antes del pedido. */
let cambio = () => {}

async function interrumpir(accion: Accion, enServidor: () => void) {
  const { ruta, listo, hacer } = ACCIONES[accion]
  iniciarSesionMock('usuario2')
  renderizar(ruta)
  await titulo(listo)
  cambio = enServidor
  if (accion !== 'guardar una cuenta') cambio()
  await hacer()
}

const cambiarYo = (cambios: object) => () => {
  usuariosMock.usuario2!.yo = { ...usuariosMock.usuario2!.yo, ...cambios }
}

test.each(TODAS)('401 al %s: vuelve al login', async (accion) => {
  await interrumpir(accion, cerrarSesionMock)
  expect(await screen.findByRole('button', { name: 'Ingresar' })).toBeVisible()
  expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
})

test.each(TODAS)('403 cambiar_password al %s: pide cambiarla', async (accion) => {
  await interrumpir(accion, cambiarYo({ debe_cambiar_password: true }))
  expect(await titulo('Elegí tu contraseña')).toBeVisible()
  expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
})

test.each(['abrir Mis cuentas', 'guardar una cuenta'] as const)(
  '409 falta_token al %s: pide el token y vuelve a la misma pantalla',
  async (accion) => {
    await interrumpir(accion, cambiarYo({ tiene_token: false }))
    expect(await titulo('Conectá tu Firefly')).toBeVisible()
    await userEvent.type(screen.getByLabelText('Token de Firefly'), 'token-ficticio')
    await userEvent.click(screen.getByRole('button', { name: 'Guardar token' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Sí, es el mío' }))
    expect(await titulo('Mis cuentas')).toBeVisible()
    expect(await screen.findByRole('button', { name: 'Editar: Visa Nación' })).toBeVisible()
  },
)

test('un usuario del servidor sin token ve el error: no lo puede cargar por la web', async () => {
  iniciarSesionMock('usuario1')
  usuariosMock.usuario1!.yo.tiene_token = false
  let consultas = 0
  const contar = ({ request }: { request: Request }) => {
    if (new URL(request.url).pathname === '/api/me') consultas++
  }
  server.events.on('request:start', contar)
  renderizar('/cuentas')
  await waitFor(() =>
    expect(screen.getByRole('alert')).toHaveTextContent('Falta cargar tu token de Firefly.'),
  )
  expect(screen.getByRole('navigation')).toBeVisible()
  // Volver a preguntar quién es no entra en un ciclo.
  await new Promise((resolve) => setTimeout(resolve, 100))
  expect(consultas).toBeLessThanOrEqual(2)
  server.events.removeListener('request:start', contar)
})
