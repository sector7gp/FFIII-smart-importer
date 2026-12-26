import { http, HttpResponse } from 'msw'
import { expect, test, vi } from 'vitest'
import { server } from './server'

const URL_PRUEBA = 'http://localhost/api/prueba'

test('responde con el handler definido', async () => {
  server.use(http.get(URL_PRUEBA, () => HttpResponse.json({ ok: true })))
  const respuesta = await fetch(URL_PRUEBA)
  expect(await respuesta.json()).toEqual({ ok: true })
})

test('una llamada sin mock la corta MSW, no la red', async () => {
  const consola = vi.spyOn(console, 'error').mockImplementation(() => {})
  await expect(fetch(URL_PRUEBA)).rejects.toThrow()
  expect(consola).toHaveBeenCalledWith(expect.stringContaining('[MSW] Error'))
  consola.mockRestore()
})
