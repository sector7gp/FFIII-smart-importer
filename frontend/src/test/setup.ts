import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterAll, afterEach, beforeAll } from 'vitest'
import { server } from '../mocks/server'
import { cerrarSesionMock } from '../mocks/sesion'

// Una llamada sin mock hace fallar el test en vez de salir a la red.
beforeAll(() => server.listen({ onUnhandledFrame: 'error' }))
afterEach(() => {
  cleanup()
  server.resetHandlers()
  cerrarSesionMock()
})
afterAll(() => server.close())
