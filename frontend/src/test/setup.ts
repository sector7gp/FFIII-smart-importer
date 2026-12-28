import { File as NodeFile } from 'node:buffer'
import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterAll, afterEach, beforeAll } from 'vitest'
import { cambiarIdioma } from '../i18n/idioma'
import { server } from '../mocks/server'
import { reiniciarPlanesMock } from '../mocks/plan'
import { reiniciarCuentasMock } from '../mocks/cuentas'
import { cerrarSesionMock, reiniciarUsuariosMock } from '../mocks/sesion'
import { reiniciarSubidasMock } from '../mocks/subidas'

// jsdom trae sus propios File y FormData, que el fetch de Node no sabe enviar: se usan los de Node,
// salvo para leer un <form>, que solo lo entiende el de jsdom.
const FormDataJsdom = globalThis.FormData
const FormDataNode = (await new Response(new URLSearchParams()).formData())
  .constructor as typeof FormData
globalThis.FormData = new Proxy(FormDataNode, {
  construct: (FormDataBase, [formulario]) =>
    formulario ? new FormDataJsdom(formulario) : new FormDataBase(),
})
globalThis.File = NodeFile as unknown as typeof File

// Una llamada sin mock hace fallar el test en vez de salir a la red.
beforeAll(() => server.listen({ onUnhandledFrame: 'error' }))
afterEach(() => {
  cleanup()
  server.resetHandlers()
  cerrarSesionMock()
  reiniciarUsuariosMock()
  reiniciarCuentasMock()
  reiniciarSubidasMock()
  reiniciarPlanesMock()
  cambiarIdioma('es')
})
afterAll(() => server.close())
