import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { viajaSinCifrar } from '../componentes/https'
import { cambiarIdioma } from '../i18n/idioma'
import { errorApi } from '../mocks/error'
import { server } from '../mocks/server'
import { iniciarSesionMock, USUARIOS_MOCK } from '../mocks/sesion'
import { renderizar } from '../test/renderizar'
import { problemaPassword } from './perfil'

const NUEVA = 'una-frase-larga-propia'
const TOKEN = 'token-ficticio'

async function cambiarPassword(actual: string, nueva = NUEVA, repetida = nueva) {
  for (const [campo, valor] of [
    ['Contraseña actual', actual],
    [/^Contraseña nueva/, nueva],
    ['Repetir la contraseña nueva', repetida],
  ] as const) {
    const entrada = await screen.findByLabelText(campo)
    await userEvent.clear(entrada)
    await userEvent.type(entrada, valor)
  }
  await userEvent.click(screen.getByRole('button', { name: 'Cambiar contraseña' }))
}

async function guardarToken(token = TOKEN) {
  await userEvent.type(await screen.findByLabelText('Token de Firefly'), token)
  await userEvent.click(screen.getByRole('button', { name: 'Guardar token' }))
}

test('primer ingreso: contraseña, token, confirmar de quién es, y recién ahí la app', async () => {
  iniciarSesionMock('usuario3')
  const queryClient = renderizar('/historial')
  expect(await screen.findByRole('heading', { name: 'Elegí tu contraseña' })).toBeVisible()
  expect(screen.queryByRole('navigation')).not.toBeInTheDocument()

  await cambiarPassword(USUARIOS_MOCK.usuario3!)
  expect(await screen.findByRole('heading', { name: 'Conectá tu Firefly' })).toBeVisible()
  await guardarToken(` ${TOKEN} `)
  expect(await screen.findByText('persona@example.com')).toBeVisible()

  // Que /api/me ya diga que hay token no saltea la confirmación.
  await queryClient.refetchQueries({ queryKey: ['me'] })
  expect(screen.getByText('persona@example.com')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Sí, es el mío' }))
  expect(await screen.findByRole('navigation')).toBeVisible()

  // No queda nada secreto en memoria.
  const enMemoria = JSON.stringify([
    queryClient.getMutationCache().getAll().map(({ state }) => state),
    queryClient.getQueryCache().getAll().map(({ state }) => state.data),
    { ...localStorage },
    { ...sessionStorage },
  ])
  expect(enMemoria).not.toContain(NUEVA)
  expect(enMemoria).not.toContain(TOKEN)
})

test('si el usuario de Firefly no es el suyo, hay que cargar otro token', async () => {
  iniciarSesionMock('usuario3')
  renderizar()
  await cambiarPassword(USUARIOS_MOCK.usuario3!)
  await guardarToken()
  await userEvent.click(await screen.findByRole('button', { name: 'No, cargar otro' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Reemplazalo por el tuyo')
  expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  await guardarToken('otro-token')
  await userEvent.click(await screen.findByRole('button', { name: 'Sí, es el mío' }))
  expect(await screen.findByRole('navigation')).toBeVisible()
})

test.each([
  ['es', 'token-ajeno', 'Ese token es del Firefly de otro usuario'],
  ['es', 'token-malo', 'Firefly no acepta ese token.'],
  ['en', 'token-ajeno', 'does not belong to your Firefly user'],
  ['en', 'token-malo', 'Firefly does not accept that token.'],
] as const)('token rechazado, %s, %s', async (idioma, token, mensaje) => {
  iniciarSesionMock('usuario2')
  cambiarIdioma(idioma)
  renderizar('/perfil')
  await userEvent.type(await screen.findByLabelText(/Token de Firefly|Firefly token/), token)
  await userEvent.click(screen.getByRole('button', { name: /Guardar token|Save token/ }))
  expect(await screen.findByRole('alert')).toHaveTextContent(mensaje)
})

test('desde Mi perfil se cambia la contraseña', async () => {
  iniciarSesionMock('usuario2')
  renderizar()
  await userEvent.click(await screen.findByRole('link', { name: 'Mi perfil (usuario2)' }))
  await cambiarPassword('no-es-la-actual')
  expect(await screen.findByRole('alert')).toHaveTextContent('La contraseña actual no es correcta.')
  await cambiarPassword(USUARIOS_MOCK.usuario2!)
  expect(await screen.findByText(/Contraseña cambiada/)).toBeVisible()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(screen.getByLabelText('Contraseña actual')).toHaveValue('')
})

test('un usuario del servidor no puede cambiar contraseña ni token', async () => {
  iniciarSesionMock('usuario1')
  renderizar('/perfil')
  expect(await screen.findByText(/definidos en el servidor/)).toBeVisible()
  expect(screen.queryByLabelText('Contraseña actual')).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Token de Firefly')).not.toBeInTheDocument()
})

test('con el back anterior a la v0.5, todo sigue como antes', async () => {
  iniciarSesionMock('usuario1')
  server.use(http.get('/api/me', () => HttpResponse.json({ usuario: 'usuario1' })))
  renderizar()
  expect(await screen.findByRole('heading', { name: 'Subir extractos' })).toBeVisible()
})

test('si una llamada dice que falta el token, lo pide', async () => {
  iniciarSesionMock('usuario2')
  renderizar()
  await screen.findByRole('heading', { name: 'Subir extractos' })
  server.use(
    http.get('/api/me', () =>
      HttpResponse.json({
        usuario: 'usuario2',
        admin: false,
        gestion: 'web',
        debe_cambiar_password: false,
        tiene_token: false,
      }),
    ),
    http.get('/api/subidas', () => errorApi(409, 'falta_token', 'Falta el token.')),
  )
  await userEvent.click(screen.getByRole('link', { name: 'Mi perfil (usuario2)' }))
  await userEvent.click(screen.getByRole('link', { name: 'Historial' }))
  await waitFor(() =>
    expect(screen.getByRole('heading', { name: 'Conectá tu Firefly' })).toBeVisible(),
  )
})

test.each([
  ['actual-ficticia', 'corta', 'corta', 'corta'],
  ['actual-ficticia', 'ñ'.repeat(37), 'ñ'.repeat(37), 'larga'],
  [NUEVA, NUEVA, NUEVA, 'igual'],
  ['actual-ficticia', NUEVA, 'otra', 'distintas'],
  ['actual-ficticia', 'a'.repeat(72), 'a'.repeat(72), null],
])('requisitos de la contraseña (%#)', (actual, nueva, repetida, problema) => {
  expect(problemaPassword(actual, nueva, repetida)).toBe(problema)
})

test('avisa sin HTTPS, salvo en esta computadora', () => {
  expect(viajaSinCifrar({ protocol: 'http:', hostname: '192.0.2.10' })).toBe(true)
  expect(viajaSinCifrar({ protocol: 'http:', hostname: 'localhost' })).toBe(false)
  expect(viajaSinCifrar({ protocol: 'https:', hostname: 'app.example.com' })).toBe(false)
})
