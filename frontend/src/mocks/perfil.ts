import { http, HttpResponse } from 'msw'
import { errorApi } from './error'
import { sinSesion, usuarioMock, usuariosMock, type UsuarioMock } from './sesion'

function actual(): UsuarioMock | undefined {
  const usuario = usuarioMock()
  return usuario === undefined ? undefined : usuariosMock[usuario]
}

function definidoEnServidor() {
  return errorApi(409, 'definido_en_servidor', 'Eso se cambia en el servidor.')
}

function invalido(campo: string, mensaje: string) {
  return errorApi(422, 'validacion', 'Hay datos inválidos.', { campos: { [campo]: mensaje } })
}

const NECESITAN_FIREFLY = /^\/api\/(cuentas|categorias|configuracion\/cuentas.*|subidas\/[^/]+\/(plan|cargar))$/

export const handlersPerfil = [
  http.put('/api/me/password', async ({ request }) => {
    const usuario = actual()
    if (!usuario) return sinSesion()
    if (usuario.yo.gestion === 'servidor') return definidoEnServidor()
    const { actual: anterior, nueva } = (await request.json()) as Record<'actual' | 'nueva', string>
    if (anterior !== usuario.password) {
      return invalido('actual', 'La contraseña actual no es correcta.')
    }
    if (nueva.length < 12 || nueva === anterior) return invalido('nueva', 'No es válida.')
    usuario.password = nueva
    usuario.yo = { ...usuario.yo, debe_cambiar_password: false }
    return new HttpResponse(null, { status: 204 })
  }),

  // Lo demás no funciona hasta completar el primer ingreso. Sin respuesta, sigue el próximo handler.
  http.all('/api/*', ({ request }) => {
    const usuario = actual()
    if (!usuario) return
    if (usuario.yo.debe_cambiar_password) {
      return errorApi(403, 'cambiar_password', 'Cambiá la contraseña provisoria para seguir.')
    }
    if (!usuario.yo.tiene_token && NECESITAN_FIREFLY.test(new URL(request.url).pathname)) {
      return errorApi(409, 'falta_token', 'Falta cargar tu token de Firefly.')
    }
    return
  }),

  http.put('/api/me/nombre', async ({ request }) => {
    const usuario = actual()
    if (!usuario) return sinSesion()
    const { nombre } = (await request.json()) as { nombre: string | null }
    const elegido = nombre?.trim()
    if (elegido !== undefined && (elegido === '' || [...elegido].length > 40)) {
      return invalido('nombre', 'Tiene que tener de 1 a 40 caracteres.')
    }
    usuario.yo = {
      ...usuario.yo,
      nombre: elegido ?? usuario.nombreFirefly ?? usuario.yo.usuario,
      nombre_personalizado: elegido !== undefined,
    }
    return HttpResponse.json(usuario.yo)
  }),

  /** Un token con "ajeno" es de otro usuario de la app; con "malo", Firefly no lo acepta. */
  http.put('/api/me/token', async ({ request }) => {
    const usuario = actual()
    if (!usuario) return sinSesion()
    if (usuario.yo.gestion === 'servidor') return definidoEnServidor()
    const { token } = (await request.json()) as { token: string }
    if (token.includes('ajeno')) {
      return errorApi(
        409,
        'token_de_otro_usuario',
        'Ese token es del Firefly de otro usuario. No se guardó.',
      )
    }
    if (token.includes('malo')) return invalido('token', 'Firefly no acepta ese token.')
    usuario.nombreFirefly = 'persona'
    usuario.yo = { ...usuario.yo, tiene_token: true }
    if (!usuario.yo.nombre_personalizado) usuario.yo.nombre = usuario.nombreFirefly
    return HttpResponse.json({ usuario_firefly: 'persona@example.com' })
  }),
]
