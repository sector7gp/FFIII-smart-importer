import { http, HttpResponse } from 'msw'
import { errorApi } from './error'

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

export function usuarioMock(): string | undefined {
  return document.cookie
    .split('; ')
    .find((cookie) => cookie.startsWith(`${COOKIE}=`))
    ?.slice(COOKIE.length + 1)
}

export function sinSesion() {
  return errorApi(401, 'no_autenticado', 'Iniciá sesión para continuar.')
}

export const handlersSesion = [
  http.post('/api/auth/login', async ({ request }) => {
    const { usuario, password } = (await request.json()) as { usuario: string; password: string }
    if (!Object.hasOwn(USUARIOS_MOCK, usuario) || USUARIOS_MOCK[usuario] !== password) {
      return errorApi(401, 'credenciales_invalidas', 'Usuario o contraseña incorrectos.')
    }
    iniciarSesionMock(usuario)
    return HttpResponse.json({ usuario })
  }),
  http.post('/api/auth/logout', () => {
    cerrarSesionMock()
    return new HttpResponse(null, { status: 204 })
  }),
  http.get('/api/me', () => {
    const usuario = usuarioMock()
    return usuario === undefined
      ? sinSesion()
      : HttpResponse.json({ usuario })
  }),
]
