import type { RequestHandler } from 'msw'
import { handlersCuentas } from './cuentas'
import { handlersPlan } from './plan'
import { handlersPerfil } from './perfil'
import { handlersSesion } from './sesion'
import { handlersSubidas } from './subidas'
import { handlersUsuarios } from './usuarios'

// Un handler por endpoint, con la forma exacta de docs/api.md y datos ficticios.
export const handlers: RequestHandler[] = [
  ...handlersSesion,
  ...handlersPerfil,
  ...handlersUsuarios,
  ...handlersCuentas,
  ...handlersSubidas,
  ...handlersPlan,
]
