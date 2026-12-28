import { http, HttpResponse } from 'msw'
import type { Yo } from '../api/esquema'
import { errorApi } from './error'

// Usuarios ficticios, solo para los mocks.
export const USUARIOS_MOCK: Record<string, string> = {
  usuario1: 'prueba1',
  usuario2: 'prueba2',
  usuario3: 'provisoria-ficticia',
}

export interface UsuarioMock {
  yo: Yo
  password: string
  activo: boolean
  creado: string | null
  /** Lo que va antes de la @ en el email de Firefly, si ya se conoce. */
  nombreFirefly: string | null
}

/** usuario1 se define en el servidor; usuario2 y usuario3, en la web. usuario3 nunca entró. */
function crearUsuarios(): Record<string, UsuarioMock> {
  const crear = (usuario: string, cambios: Partial<Yo>): UsuarioMock => ({
    password: USUARIOS_MOCK[usuario]!,
    activo: true,
    creado: cambios.gestion === 'servidor' ? null : '2026-12-28T10:15:00-03:00',
    nombreFirefly: null,
    yo: {
      usuario,
      nombre: usuario,
      nombre_personalizado: false,
      admin: false,
      gestion: 'web',
      debe_cambiar_password: false,
      tiene_token: true,
      ...cambios,
    },
  })
  return {
    usuario1: {
      ...crear('usuario1', { admin: true, gestion: 'servidor', nombre: 'persona' }),
      nombreFirefly: 'persona',
    },
    usuario2: crear('usuario2', {}),
    usuario3: crear('usuario3', { debe_cambiar_password: true, tiene_token: false }),
  }
}

// En memoria: al recargar la página vuelve al estado inicial.
export let usuariosMock = crearUsuarios()

export function reiniciarUsuariosMock() {
  usuariosMock = crearUsuarios()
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
    const encontrado = Object.hasOwn(usuariosMock, usuario) ? usuariosMock[usuario] : undefined
    if (!encontrado?.activo || encontrado.password !== password) {
      return errorApi(401, 'credenciales_invalidas', 'Usuario o contraseña incorrectos.')
    }
    iniciarSesionMock(usuario)
    return HttpResponse.json(encontrado.yo)
  }),
  http.post('/api/auth/logout', () => {
    cerrarSesionMock()
    return new HttpResponse(null, { status: 204 })
  }),
  http.get('/api/me', () => {
    const usuario = usuarioMock()
    return usuario === undefined ? sinSesion() : HttpResponse.json(usuariosMock[usuario]!.yo)
  }),
]
