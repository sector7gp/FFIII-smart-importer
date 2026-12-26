import createClient from 'openapi-fetch'
import type { CuerpoError, paths } from './esquema'

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  // Se resuelve en cada llamada para que MSW pueda interceptarla.
  fetch: (pedido) => globalThis.fetch(pedido),
})

export class ErrorApi extends Error {
  /** `codigo` del error de la API, o `null` si no lo mandó ella. */
  readonly codigo: string | null

  constructor(mensaje: string, codigo: string | null = null) {
    super(mensaje)
    this.name = 'ErrorApi'
    this.codigo = codigo
  }
}

export function esSinSesion(error: unknown): boolean {
  return error instanceof ErrorApi && error.codigo === 'no_autenticado'
}

/** Espera una llamada de `api` y convierte cualquier falla en un `ErrorApi` con mensaje para mostrar. */
export async function resolver<T>(
  llamada: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let resultado
  try {
    resultado = await llamada
  } catch {
    throw new ErrorApi('No se pudo conectar con el servidor.')
  }
  const { data, error, response } = resultado
  if (!response.ok) {
    // Un proxy caído, por ejemplo, responde sin el cuerpo de error de la API.
    const deApi = (error as Partial<CuerpoError> | undefined)?.error
    throw new ErrorApi(
      deApi?.mensaje ?? `El servidor respondió con un error (${response.status}).`,
      deApi?.codigo,
    )
  }
  return data as T
}
