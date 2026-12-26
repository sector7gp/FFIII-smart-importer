import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http } from 'msw'
import { expect, test, vi } from 'vitest'
import { errorApi } from '../mocks/error'
import { server } from '../mocks/server'
import { iniciarSesionMock } from '../mocks/sesion'
import { renderizar } from '../test/renderizar'

const elegir = async (idioma: string) =>
  userEvent.click(await screen.findByRole('button', { name: idioma }))
const fila = (nombre: string) => screen.findByRole('row', { name: new RegExp(nombre) })

test('el idioma se elige en el login y traduce los errores ya visibles', async () => {
  renderizar()
  await userEvent.type(await screen.findByLabelText('Usuario'), 'usuario1')
  await userEvent.type(screen.getByLabelText('Contraseña'), 'otra')
  await userEvent.click(screen.getByRole('button', { name: 'Ingresar' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Usuario o contraseña incorrectos.')

  await elegir('English')
  expect(screen.getByRole('alert')).toHaveTextContent('Wrong username or password.')
  // Cambiar de idioma no borra lo escrito.
  expect(screen.getByLabelText('Username')).toHaveValue('usuario1')
  expect(document.documentElement).toHaveAttribute('lang', 'en')

  await elegir('Español')
  expect(screen.getByLabelText('Usuario')).toBeVisible()
})

test('el circuito completo en inglés', async () => {
  iniciarSesionMock('usuario1')
  renderizar('/subir')
  await elegir('English')
  await userEvent.upload(
    screen.getByLabelText(/Drag your statements/),
    ['visa_dic.pdf', 'resumen_nacion.pdf'].map((nombre) => new File(['x'], nombre)),
  )
  // El motivo llega en español: se traduce por su código.
  expect(await fila('resumen_nacion.pdf')).toHaveTextContent('belongs to an account of the other')
  expect(await fila('visa_dic.pdf')).toHaveTextContent('20/11/2026 to 17/12/2026')

  await userEvent.click(screen.getByRole('link', { name: 'Review visa_dic.pdf' }))
  const tienda = await fila('TIENDA EJEMPLO')
  expect(tienda).toHaveTextContent('Installment 05/12')
  expect(tienda).toHaveTextContent('-$ 12.500,00')
  await userEvent.click(screen.getByRole('button', { name: 'Import into Firefly' }))
  expect(screen.getByRole('region', { name: 'Import 6 transactions into Firefly?' })).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  await userEvent.click(screen.getByRole('link', { name: 'History' }))
  expect(await fila('resumen_visa_oct_2026.pdf')).toHaveTextContent('Imported: 11')
})

test('un código sin traducción muestra el mensaje de la API', async () => {
  iniciarSesionMock('usuario1')
  server.use(http.get('/api/subidas', () => errorApi(418, 'codigo_nuevo', 'Mensaje de la API.')))
  renderizar('/historial')
  await elegir('English')
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Mensaje de la API.'))
})

test('recuerda la elección al volver a abrir', async () => {
  renderizar()
  await elegir('English')
  vi.resetModules()
  const { useIdioma } = await import('./idioma')
  const { renderHook } = await import('@testing-library/react')
  expect(renderHook(() => useIdioma()).result.current).toBe('en')
})
