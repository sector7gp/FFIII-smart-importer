// TODO contrato: tipos de docs/api.md v0.6, a mano hasta que el back la implemente.
// Después salen de `generado.ts` y este archivo se borra.
import type { components } from './generado'

type Esquemas = components['schemas']
type Json<Cuerpo> = { headers: Record<string, unknown>; content: { 'application/json': Cuerpo } }

export type Yo = Esquemas['Perfil'] & { nombre: string; nombre_personalizado: boolean }
export type Usuario = Esquemas['DatosUsuario'] & { nombre: string | null }

export interface PathsV06 {
  '/api/me/nombre': {
    put: {
      parameters: { query?: never; header?: never; path?: never; cookie?: never }
      requestBody: { content: { 'application/json': { nombre: string | null } } }
      responses: { 200: Json<Yo>; default: Json<Esquemas['RespuestaError']> }
    }
  }
}
