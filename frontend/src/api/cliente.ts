import createClient from 'openapi-fetch'
import type { CuerpoError, paths } from './esquema'

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  // Se resuelve en cada llamada para que MSW pueda interceptarla.
  fetch: (pedido) => globalThis.fetch(pedido),
})

export class ErrorApi extends Error {
  /** `codigo` de la API o, si no lo mandó ella, `sin_conexion`, `http` o `login_sin_sesion`. */
  readonly codigo: string
  readonly status: number | null

  constructor(codigo: string, mensaje = codigo, status: number | null = null) {
    super(mensaje)
    this.name = 'ErrorApi'
    this.codigo = codigo
    this.status = status
  }
}

export function esSinSesion(error: unknown): boolean {
  return error instanceof ErrorApi && error.codigo === 'no_autenticado'
}

/** Espera una llamada de `api` y convierte cualquier falla en un `ErrorApi`. */
export async function resolver<T>(
  llamada: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let resultado
  try {
    resultado = await llamada
  } catch {
    throw new ErrorApi('sin_conexion')
  }
  const { data, error, response } = resultado
  if (!response.ok) {
    // Un proxy caído, por ejemplo, responde sin el cuerpo de error de la API.
    const deApi = (error as Partial<CuerpoError> | undefined)?.error
    throw new ErrorApi(deApi?.codigo ?? 'http', deApi?.mensaje, response.status)
  }
  return data as T
}
