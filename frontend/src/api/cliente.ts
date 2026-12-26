import createClient from 'openapi-fetch'
import type { paths } from './esquema'

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  // Se resuelve en cada llamada para que MSW pueda interceptarla.
  fetch: (pedido) => globalThis.fetch(pedido),
})

export class ErrorApi extends Error {
  /** Código HTTP, o `null` si no hubo respuesta. */
  readonly status: number | null

  constructor(mensaje: string, status: number | null) {
    super(mensaje)
    this.name = 'ErrorApi'
    this.status = status
  }
}

function mensajeDeApi(cuerpo: unknown): string | undefined {
  const mensaje = (cuerpo as { error?: { mensaje?: unknown } } | undefined)?.error?.mensaje
  return typeof mensaje === 'string' ? mensaje : undefined
}

/** Espera una llamada de `api` y convierte cualquier falla en un `ErrorApi` con mensaje para mostrar. */
export async function resolver<T>(
  llamada: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let resultado
  try {
    resultado = await llamada
  } catch {
    throw new ErrorApi('No se pudo conectar con el servidor.', null)
  }
  const { data, error, response } = resultado
  if (!response.ok) {
    throw new ErrorApi(
      mensajeDeApi(error) ?? `El servidor respondió con un error (${response.status}).`,
      response.status,
    )
  }
  return data as T
}
