import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test } from 'vitest'
import { cerrarSesionMock, iniciarSesionMock, USUARIOS_MOCK } from '../mocks/sesion'
import { renderizar } from '../test/renderizar'

/** Lo que hace otra pestaña del mismo navegador al entrar o salir. */
function avisarDesdeOtraPestana() {
  const canal = new BroadcastChannel('sesion')
  canal.postMessage(null)
  canal.close()
}

async function entrarComo(usuario: string) {
  iniciarSesionMock(usuario)
  const queryClient = renderizar('/historial')
  await screen.findByText('resumen_visa_oct_2026.pdf')
  await waitFor(() => expect(queryClient.getQueryData(['cuentas'])).toBeDefined())
  return queryClient
}

test('si en otra pestaña entra el otro usuario, avisa y no deja nada del anterior', async () => {
  const queryClient = await entrarComo('usuario1')
  iniciarSesionMock('usuario2')
  avisarDesdeOtraPestana()

  expect(await screen.findByRole('alert')).toHaveTextContent('Ahora la sesión es de usuario2')
  expect(screen.queryByText('resumen_visa_oct_2026.pdf')).not.toBeInTheDocument()
  expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  expect(queryClient.getQueryData(['cuentas'])).toBeUndefined()

  await userEvent.click(screen.getByRole('button', { name: 'Seguir como usuario2' }))
  expect(await screen.findByRole('heading', { name: 'Subir extractos' })).toBeVisible()
  expect(screen.getByText('usuario2')).toBeVisible()
  await userEvent.click(screen.getByRole('link', { name: 'Historial' }))
  expect(await screen.findByText('Todavía no subiste ningún extracto.')).toBeVisible()
})

test('también lo nota al volver a la pestaña, sin aviso de la otra', async () => {
  await entrarComo('usuario1')
  iniciarSesionMock('usuario2')
  window.dispatchEvent(new Event('visibilitychange'))
  expect(await screen.findByRole('alert')).toHaveTextContent('Ahora la sesión es de usuario2')
})

test('si en otra pestaña se cierra la sesión, vuelve al login', async () => {
  const queryClient = await entrarComo('usuario1')
  cerrarSesionMock()
  avisarDesdeOtraPestana()
  expect(await screen.findByLabelText('Usuario')).toBeVisible()
  expect(queryClient.getQueryData(['subidas'])).toBeUndefined()
})

test('entrar y salir avisa a las otras pestañas', async () => {
  let avisos = 0
  const canal = new BroadcastChannel('sesion')
  canal.onmessage = () => avisos++
  await entrarComo('usuario1')
  await userEvent.click(screen.getByRole('button', { name: 'Salir' }))
  await screen.findByLabelText('Usuario')
  await waitFor(() => expect(avisos).toBe(1))
  canal.close()
})

test('avisa aunque antes se haya cerrado la sesión en la otra pestaña', async () => {
  await entrarComo('usuario1')
  cerrarSesionMock()
  avisarDesdeOtraPestana()
  await screen.findByLabelText('Usuario')
  iniciarSesionMock('usuario2')
  avisarDesdeOtraPestana()
  expect(await screen.findByRole('alert')).toHaveTextContent('Ahora la sesión es de usuario2')
})

test('salir y entrar con el otro usuario en la misma pestaña no avisa nada', async () => {
  await entrarComo('usuario1')
  await userEvent.click(screen.getByRole('button', { name: 'Salir' }))
  await userEvent.type(await screen.findByLabelText('Usuario'), 'usuario2')
  await userEvent.type(screen.getByLabelText('Contraseña'), USUARIOS_MOCK.usuario2!)
  await userEvent.click(screen.getByRole('button', { name: 'Ingresar' }))
  expect(await screen.findByRole('heading', { name: 'Subir extractos' })).toBeVisible()
  expect(screen.getByText('usuario2')).toBeVisible()
})
