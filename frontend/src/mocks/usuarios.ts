import { http, HttpResponse } from 'msw'
import type { Usuario } from '../api/esquema'
import { errorApi } from './error'
import { sinSesion, usuarioMock, usuariosMock, type UsuarioMock } from './sesion'

const PROVISORIA = 'provisoria-ficticia'

function datos({ yo, activo, creado }: UsuarioMock): Usuario {
  const { nombre, nombre_personalizado, ...resto } = yo
  return { ...resto, nombre: nombre_personalizado ? nombre : null, activo, creado }
}

/** La respuesta de error si quien llama no es el administrador. */
function sinPermiso() {
  const usuario = usuarioMock()
  if (usuario === undefined) return sinSesion()
  if (usuariosMock[usuario]!.yo.admin) return undefined
  return errorApi(403, 'no_autorizado', 'Solo el administrador puede hacer esto.')
}

function buscar(usuario: unknown): UsuarioMock | Response {
  const encontrado = usuariosMock[String(usuario)]
  if (!encontrado) return errorApi(404, 'no_encontrado', 'El usuario no existe.')
  if (encontrado.yo.gestion === 'servidor') {
    return errorApi(409, 'definido_en_servidor', 'Este usuario se administra en el servidor.')
  }
  return encontrado
}

export const handlersUsuarios = [
  http.get('/api/usuarios', () => {
    const usuarios = Object.values(usuariosMock)
      .map(datos)
      .sort((a, b) => Number(b.admin) - Number(a.admin) || a.usuario.localeCompare(b.usuario))
    return sinPermiso() ?? HttpResponse.json({ usuarios })
  }),

  http.post('/api/usuarios', async ({ request }) => {
    const error = sinPermiso()
    if (error) return error
    const { usuario } = (await request.json()) as { usuario: string }
    if (!/^[a-z0-9_]{3,30}$/.test(usuario)) {
      return errorApi(422, 'validacion', 'Hay datos inválidos.', {
        campos: {
          usuario: 'Usá de 3 a 30 letras minúsculas sin acento, números o guion bajo.',
        },
      })
    }
    if (Object.hasOwn(usuariosMock, usuario)) {
      return errorApi(409, 'usuario_existente', 'Ya hay un usuario con ese nombre.')
    }
    const nuevo: UsuarioMock = {
      password: PROVISORIA,
      activo: true,
      creado: '2026-12-28T11:30:00-03:00',
      nombreFirefly: null,
      yo: {
        usuario,
        nombre: usuario,
        nombre_personalizado: false,
        admin: false,
        gestion: 'web',
        debe_cambiar_password: true,
        tiene_token: false,
      },
    }
    usuariosMock[usuario] = nuevo
    return HttpResponse.json(
      { usuario: datos(nuevo), password_provisoria: PROVISORIA },
      { status: 201 },
    )
  }),

  http.patch('/api/usuarios/:usuario', async ({ request, params }) => {
    const error = sinPermiso()
    if (error) return error
    const usuario = buscar(params.usuario)
    if (usuario instanceof Response) return usuario
    usuario.activo = ((await request.json()) as { activo: boolean }).activo
    return HttpResponse.json(datos(usuario))
  }),

  http.post('/api/usuarios/:usuario/password', ({ params }) => {
    const error = sinPermiso()
    if (error) return error
    const usuario = buscar(params.usuario)
    if (usuario instanceof Response) return usuario
    usuario.password = PROVISORIA
    usuario.yo = { ...usuario.yo, debe_cambiar_password: true }
    return HttpResponse.json({ usuario: datos(usuario), password_provisoria: PROVISORIA })
  }),
]
