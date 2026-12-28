// TODO contrato: tipos de docs/api.md v0.5, a mano hasta que el back la implemente.
// Después salen de `generado.ts` y este archivo se borra.
import type { components } from './generado'

type RespuestaError = components['schemas']['RespuestaError']

export interface Yo {
  usuario: string
  admin: boolean
  gestion: 'servidor' | 'web'
  debe_cambiar_password: boolean
  tiene_token: boolean
}

interface Operacion<Cuerpo, Estado extends number, Respuesta> {
  parameters: { query?: never; header?: never; path?: never; cookie?: never }
  requestBody: { content: { 'application/json': Cuerpo } }
  responses: Record<Estado, { headers: Record<string, unknown>; content: Respuesta }> & {
    default: { headers: Record<string, unknown>; content: { 'application/json': RespuestaError } }
  }
}

export interface PathsV05 {
  '/api/me/password': { put: Operacion<{ actual: string; nueva: string }, 204, never> }
  '/api/me/token': {
    put: Operacion<{ token: string }, 200, { 'application/json': { usuario_firefly: string } }>
  }
}
