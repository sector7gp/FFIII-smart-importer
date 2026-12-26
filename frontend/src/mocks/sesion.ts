import { http, HttpResponse } from 'msw'

// Usuarios ficticios, solo para los mocks.
export const USUARIOS_MOCK: Record<string, string> = {
  usuario1: 'prueba1',
  usuario2: 'prueba2',
}

// Cookie propia de los mocks: así la sesión sobrevive a una recarga en `npm run dev`.
const COOKIE = 'mock_sesion'

export function iniciarSesionMock(usuario: string) {
  document.cookie = `${COOKIE}=${usuario}; path=/; samesite=strict`
}

export function cerrarSesionMock() {
  document.cookie = `${COOKIE}=; path=/; max-age=0`
}

function usuarioMock(): string | undefined {
  return document.cookie
    .split('; ')
    .find((cookie) => cookie.startsWith(`${COOKIE}=`))
    ?.slice(COOKIE.length + 1)
}

function error401(codigo: string, mensaje: string) {
  return HttpResponse.json({ error: { codigo, mensaje, detalle: {} } }, { status: 401 })
}

// TODO contrato: ajustar a los ejemplos de docs/api.md cuando exista.
export const handlersSesion = [
  http.post('/api/auth/login', async ({ request }) => {
    const { usuario, password } = (await request.json()) as { usuario: string; password: string }
    if (!Object.hasOwn(USUARIOS_MOCK, usuario) || USUARIOS_MOCK[usuario] !== password) {
      return error401('credenciales_invalidas', 'Usuario o contraseña incorrectos.')
    }
    iniciarSesionMock(usuario)
    return new HttpResponse(null, { status: 204 })
  }),
  http.post('/api/auth/logout', () => {
    cerrarSesionMock()
    return new HttpResponse(null, { status: 204 })
  }),
  http.get('/api/me', () => {
    const usuario = usuarioMock()
    return usuario === undefined
      ? error401('sin_sesion', 'Iniciá sesión para continuar.')
      : HttpResponse.json({ usuario })
  }),
]
