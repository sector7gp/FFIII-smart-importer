import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http } from 'msw'
import { afterEach, expect, test, vi } from 'vitest'
import { cambiarIdioma } from '../i18n/idioma'
import { errorApi } from '../mocks/error'
import { server } from '../mocks/server'
import { iniciarSesionMock, usuariosMock } from '../mocks/sesion'
import { renderizar } from '../test/renderizar'

const PROVISORIA = 'provisoria-ficticia'

afterEach(() => vi.restoreAllMocks())

const fila = (usuario: string) => screen.findByRole('row', { name: new RegExp(`^${usuario}`) })

async function crear(usuario: string) {
  await userEvent.type(await screen.findByLabelText('Usuario nuevo'), usuario)
  await userEvent.click(screen.getByRole('button', { name: 'Crear usuario' }))
}

test('solo el administrador ve la pantalla', async () => {
  iniciarSesionMock('usuario2')
  renderizar('/usuarios')
  expect(await screen.findByRole('link', { name: 'Historial' })).toBeVisible()
  expect(screen.queryByRole('link', { name: 'Usuarios' })).not.toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Usuarios' })).not.toBeInTheDocument()
})

test('lista los usuarios; los del servidor no se tocan', async () => {
  iniciarSesionMock('usuario1')
  renderizar()
  await userEvent.click(await screen.findByRole('link', { name: 'Usuarios' }))
  expect(await fila('usuario1')).toHaveTextContent('AdministradorActivo—Se administra en el servidor')
  expect(within(await fila('usuario1')).queryByRole('button')).not.toBeInTheDocument()
  expect(await fila('usuario3')).toHaveTextContent('no cambió la contraseña provisoria')
  expect(await fila('usuario3')).toHaveTextContent('no cargó su token')
  expect(await fila('usuario2')).toHaveTextContent('28/12/2026 10:15')
})

test('al crear, la contraseña provisoria se copia y se muestra una sola vez', async () => {
  iniciarSesionMock('usuario1')
  const queryClient = renderizar('/usuarios')
  const user = userEvent.setup()
  await crear('persona_nueva')
  const panel = await screen.findByRole('region', { name: /provisoria de persona_nueva/ })
  expect(within(panel).getByRole('textbox')).toHaveValue(PROVISORIA)
  expect(await fila('persona_nueva')).toBeVisible()
  expect(screen.getByLabelText('Usuario nuevo')).toHaveValue('')

  await user.click(within(panel).getByRole('button', { name: 'Copiar' }))
  expect(await within(panel).findByText('Copiada.')).toBeVisible()
  expect(await navigator.clipboard.readText()).toBe(PROVISORIA)

  const enMemoria = JSON.stringify([
    queryClient.getMutationCache().getAll().map(({ state }) => state),
    queryClient.getQueryCache().getAll().map(({ state }) => state.data),
    { ...localStorage },
    { ...sessionStorage },
  ])
  expect(enMemoria).not.toContain(PROVISORIA)

  await user.click(within(panel).getByRole('button', { name: 'Listo, ocultarla' }))
  expect(screen.queryByDisplayValue(PROVISORIA)).not.toBeInTheDocument()
})

test('sin portapapeles (sin HTTPS), la deja seleccionada', async () => {
  iniciarSesionMock('usuario1')
  renderizar('/usuarios')
  const user = userEvent.setup()
  await crear('persona_nueva')
  vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new Error('no disponible'))
  await user.click(await screen.findByRole('button', { name: 'Copiar' }))
  expect(await screen.findByText(/Quedó seleccionada/)).toBeVisible()
  const campo = screen.getByDisplayValue<HTMLInputElement>(PROVISORIA)
  expect(campo.value.slice(campo.selectionStart!, campo.selectionEnd!)).toBe(PROVISORIA)
})

test('crear otro no hace perder la contraseña que todavía no se copió', async () => {
  iniciarSesionMock('usuario1')
  renderizar('/usuarios')
  await crear('persona_uno')
  await screen.findByRole('region', { name: /persona_uno/ })
  await crear('persona_dos')
  expect(await screen.findByRole('region', { name: /persona_dos/ })).toBeVisible()
  expect(screen.getByRole('region', { name: /persona_uno/ })).toBeVisible()
})

test.each([
  ['es', 'usuario2', 'Ya hay un usuario con ese nombre.'],
  ['es', 'Persona', 'Usá de 3 a 30 letras minúsculas'],
  ['en', 'usuario2', 'There is already a user with that name.'],
  ['en', 'Persona', 'Use 3 to 30 lowercase letters'],
] as const)('no se puede crear, %s, %s', async (idioma, usuario, mensaje) => {
  iniciarSesionMock('usuario1')
  cambiarIdioma(idioma)
  renderizar('/usuarios')
  await userEvent.type(await screen.findByLabelText(/Usuario nuevo|New user/), usuario)
  await userEvent.click(screen.getByRole('button', { name: /Crear usuario|Create user/ }))
  expect(await screen.findByRole('alert')).toHaveTextContent(mensaje)
})

test('desactivar pide confirmación; activar, no', async () => {
  iniciarSesionMock('usuario1')
  const confirmar = vi
    .spyOn(window, 'confirm')
    .mockReturnValueOnce(false)
    .mockReturnValueOnce(true)
  renderizar('/usuarios')
  const desactivar = await screen.findByRole('button', { name: 'Desactivar: usuario2' })
  await userEvent.click(desactivar)
  expect(usuariosMock.usuario2!.activo).toBe(true)
  await userEvent.click(desactivar)
  const activar = await screen.findByRole('button', { name: 'Activar: usuario2' })
  expect(await fila('usuario2')).toHaveTextContent('Desactivado')
  await waitFor(() => expect(activar).toBeEnabled())
  await userEvent.click(activar)
  expect(await screen.findByRole('button', { name: 'Desactivar: usuario2' })).toBeVisible()
  expect(confirmar).toHaveBeenCalledTimes(2)
})

test('resetear pide confirmación y muestra la contraseña nueva', async () => {
  iniciarSesionMock('usuario1')
  vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
  renderizar('/usuarios')
  const resetear = await screen.findByRole('button', { name: 'Resetear contraseña: usuario2' })
  await userEvent.click(resetear)
  expect(usuariosMock.usuario2!.yo.debe_cambiar_password).toBe(false)
  await userEvent.click(resetear)
  expect(await screen.findByRole('region', { name: /provisoria de usuario2/ })).toBeVisible()
  await waitFor(async () =>
    expect(await fila('usuario2')).toHaveTextContent('no cambió la contraseña provisoria'),
  )
})

test('si deja de ser administrador, la pantalla se va', async () => {
  iniciarSesionMock('usuario1')
  usuariosMock.usuario1!.yo.admin = true
  server.use(
    http.get('/api/usuarios', () => {
      usuariosMock.usuario1!.yo.admin = false
      return errorApi(403, 'no_autorizado', 'Solo el administrador puede hacer esto.')
    }),
  )
  renderizar('/usuarios')
  await screen.findByRole('link', { name: 'Historial' })
  await waitFor(() =>
    expect(screen.queryByRole('link', { name: 'Usuarios' })).not.toBeInTheDocument(),
  )
})
