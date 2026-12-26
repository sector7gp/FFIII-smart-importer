import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, test } from 'vitest'
import { server } from './mocks/server'
import { cerrarSesionMock, iniciarSesionMock, USUARIOS_MOCK } from './mocks/sesion'
import { renderizar } from './test/renderizar'

async function ingresar(usuario: string, password: string) {
  await userEvent.type(await screen.findByLabelText('Usuario'), usuario)
  await userEvent.type(screen.getByLabelText('Contraseña'), password)
  await userEvent.click(screen.getByRole('button', { name: 'Ingresar' }))
}

describe('sin sesión', () => {
  test('una ruta protegida lleva al login', async () => {
    renderizar('/historial')
    expect(screen.getByRole('status')).toHaveTextContent('Cargando…')
    expect(await screen.findByLabelText('Usuario')).toBeVisible()
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  })

  test('con credenciales válidas entra a Subir', async () => {
    renderizar()
    await ingresar('usuario1', USUARIOS_MOCK.usuario1!)
    expect(await screen.findByRole('heading', { name: 'Subir extractos' })).toBeVisible()
    expect(screen.getByText('usuario1')).toBeVisible()
  })

  test('con credenciales inválidas muestra el mensaje de la API', async () => {
    renderizar()
    await ingresar('usuario1', 'otra')
    expect(await screen.findByRole('alert')).toHaveTextContent('Usuario o contraseña incorrectos.')
    expect(screen.getByRole('button', { name: 'Ingresar' })).toBeEnabled()
  })

  test('si el login no deja sesión, avisa', async () => {
    server.use(http.post('/api/auth/login', () => HttpResponse.json({ usuario: 'usuario1' })))
    renderizar()
    await ingresar('usuario1', 'x')
    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo iniciar la sesión.')
  })
})

describe('con sesión', () => {
  test('la raíz lleva a Subir y se navega a Historial', async () => {
    iniciarSesionMock('usuario1')
    renderizar()
    // El menú aparece antes de la redirección: hay que esperar a la pantalla.
    await screen.findByRole('heading', { name: 'Subir extractos' })
    expect(screen.getByRole('link', { name: 'Subir' })).toHaveAttribute('aria-current', 'page')
    await userEvent.click(screen.getByRole('link', { name: 'Historial' }))
    expect(screen.getByRole('heading', { name: 'Historial' })).toBeVisible()
  })

  test('/login lleva a Subir', async () => {
    iniciarSesionMock('usuario1')
    renderizar('/login')
    expect(await screen.findByRole('heading', { name: 'Subir extractos' })).toBeVisible()
  })

  test('una ruta desconocida muestra el aviso', async () => {
    iniciarSesionMock('usuario1')
    renderizar('/no-existe')
    expect(await screen.findByRole('heading', { name: 'Página no encontrada' })).toBeVisible()
  })

  test('Salir vuelve al login y borra los datos en memoria', async () => {
    iniciarSesionMock('usuario1')
    const queryClient = renderizar()
    const salir = await screen.findByRole('button', { name: 'Salir' })
    await waitFor(() => expect(queryClient.getQueryData(['subidas'])).toBeDefined())
    await userEvent.click(salir)
    expect(await screen.findByLabelText('Usuario')).toBeVisible()
    expect(queryClient.getQueryData(['subidas'])).toBeUndefined()
  })

  test('si la sesión vence, la próxima llamada vuelve al login', async () => {
    iniciarSesionMock('usuario1')
    renderizar('/historial')
    await screen.findByRole('heading', { name: 'Historial' })
    cerrarSesionMock()
    await userEvent.click(screen.getByRole('link', { name: 'Subir' }))
    expect(await screen.findByLabelText('Usuario')).toBeVisible()
  })

  test('si Salir falla, avisa y mantiene la sesión', async () => {
    iniciarSesionMock('usuario1')
    server.use(http.post('/api/auth/logout', () => new HttpResponse('x', { status: 500 })))
    renderizar()
    await userEvent.click(await screen.findByRole('button', { name: 'Salir' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo cerrar la sesión')
    expect(screen.getByText('usuario1')).toBeVisible()
  })
})

test('si el servidor no responde, avisa y permite reintentar', async () => {
  iniciarSesionMock('usuario1')
  server.use(http.get('/api/me', () => HttpResponse.error(), { once: true }))
  renderizar()
  expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo conectar con el servidor.')
  await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
  expect(await screen.findByRole('heading', { name: 'Subir extractos' })).toBeVisible()
})
