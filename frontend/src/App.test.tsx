import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { expect, test } from 'vitest'
import { App } from './App'

function renderizar(ruta = '/') {
  render(
    <MemoryRouter initialEntries={[ruta]}>
      <App />
    </MemoryRouter>,
  )
}

test('la raíz lleva a Subir y muestra el usuario', () => {
  renderizar()
  expect(screen.getByRole('heading', { name: 'Subir extractos' })).toBeVisible()
  expect(screen.getByText('usuario1')).toBeVisible()
  expect(screen.getByRole('link', { name: 'Subir' })).toHaveAttribute('aria-current', 'page')
})

test('navega a Historial', async () => {
  renderizar()
  await userEvent.click(screen.getByRole('link', { name: 'Historial' }))
  expect(screen.getByRole('heading', { name: 'Historial' })).toBeVisible()
})

test('una ruta desconocida muestra el aviso', () => {
  renderizar('/no-existe')
  expect(screen.getByRole('heading', { name: 'Página no encontrada' })).toBeVisible()
})

test('Salir oculta el usuario, el menú y la pantalla', async () => {
  renderizar()
  await userEvent.click(screen.getByRole('button', { name: 'Salir' }))
  expect(screen.getByRole('status')).toHaveTextContent('Cerraste la sesión.')
  expect(screen.queryByText('usuario1')).not.toBeInTheDocument()
  expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  expect(screen.queryByRole('heading')).not.toBeInTheDocument()
})
