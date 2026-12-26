import type { RequestHandler } from 'msw'
import { handlersSesion } from './sesion'
import { handlersSubidas } from './subidas'

// Un handler por endpoint, con la forma exacta de docs/api.md y datos ficticios.
export const handlers: RequestHandler[] = [...handlersSesion, ...handlersSubidas]
