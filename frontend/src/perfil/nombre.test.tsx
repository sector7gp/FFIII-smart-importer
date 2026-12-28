import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import type { Yo } from '../api/esquema'
import { cambiarIdioma } from '../i18n/idioma'
import { server } from '../mocks/server'
import { iniciarSesionMock, usuariosMock } from '../mocks/sesion'
import { renderizar } from '../test/renderizar'

async function elegir(nombre: string) {
  const campo = await screen.findByLabelText(/Nombre para mostrar|Display name/)
  await userEvent.clear(campo)
  await userEvent.type(campo, nombre)
  await userEvent.click(screen.getByRole('button', { name: /Guardar nombre|Save name/ }))
}

test('se cambia desde Mi perfil, también si lo administra el servidor, y se puede volver atrás', async () => {
  iniciarSesionMock('usuario1')
  renderizar('/perfil')
  expect(await screen.findByRole('link', { name: 'Mi perfil (persona)' })).toHaveTextContent('persona')
  expect(screen.queryByRole('button', { name: /por defecto/ })).not.toBeInTheDocument()

  await elegir('  Persona Ejemplo ')
  expect(await screen.findByRole('link', { name: 'Mi perfil (Persona Ejemplo)' })).toBeVisible()
  expect(screen.getByText('Nombre guardado.')).toBeVisible()
  expect(screen.getByLabelText(/Nombre para mostrar/)).toHaveValue('Persona Ejemplo')

  await userEvent.click(screen.getByRole('button', { name: 'Volver al nombre por defecto' }))
  expect(await screen.findByRole('link', { name: 'Mi perfil (persona)' })).toBeVisible()
  expect(screen.getByLabelText(/Nombre para mostrar/)).toHaveValue('persona')
  expect(usuariosMock.usuario1!.yo.nombre_personalizado).toBe(false)
})

test.each([
  ['es', 'Tiene que tener de 1 a 40 caracteres.'],
  ['en', 'Use 1 to 40 characters.'],
] as const)('solo espacios no es un nombre, %s', async (idioma, mensaje) => {
  iniciarSesionMock('usuario1')
  cambiarIdioma(idioma)
  renderizar('/perfil')
  await elegir('   ')
  expect(await screen.findByRole('alert')).toHaveTextContent(mensaje)
})

test('al cargar el token, el nombre por defecto pasa a ser el de Firefly', async () => {
  iniciarSesionMock('usuario2')
  renderizar('/perfil')
  expect(await screen.findByRole('link', { name: 'Mi perfil (usuario2)' })).toBeVisible()
  await userEvent.type(screen.getByLabelText('Token de Firefly'), 'token-ficticio')
  await userEvent.click(screen.getByRole('button', { name: 'Guardar token' }))
  expect(await screen.findByRole('link', { name: 'Mi perfil (persona)' })).toBeVisible()
  expect(screen.getByText('persona@example.com')).toBeVisible()
  expect(screen.getByLabelText(/Nombre para mostrar/)).toHaveValue('persona')
})

test('en Usuarios se ve junto al usuario, solo si lo eligió', async () => {
  iniciarSesionMock('usuario1')
  usuariosMock.usuario2!.yo = {
    ...usuariosMock.usuario2!.yo,
    nombre: 'Otra Persona',
    nombre_personalizado: true,
  }
  renderizar('/usuarios')
  const encabezado = async (usuario: string) =>
    within(await screen.findByRole('row', { name: new RegExp(`^${usuario}`) })).getByRole(
      'rowheader',
    )
  expect(await encabezado('usuario2')).toHaveTextContent('usuario2Otra Persona')
  // El de usuario1 sale del email: no se muestra.
  expect(await encabezado('usuario1')).toHaveTextContent('usuario1Administrador')
})

test('con el back anterior a la v0.6 se ve el usuario', async () => {
  iniciarSesionMock('usuario1')
  const anterior: Partial<Yo> = { ...usuariosMock.usuario1!.yo }
  delete anterior.nombre
  delete anterior.nombre_personalizado
  server.use(http.get('/api/me', () => HttpResponse.json(anterior)))
  renderizar()
  expect(await screen.findByRole('link', { name: 'Mi perfil (usuario1)' })).toBeVisible()
})
