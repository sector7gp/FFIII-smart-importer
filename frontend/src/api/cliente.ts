import createClient from 'openapi-fetch'
import type { CuerpoError, paths } from './esquema'

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  // Se resuelve en cada llamada para que MSW pueda interceptarla.
  fetch: (pedido) => globalThis.fetch(pedido),
})

export class ErrorApi extends Error {
  /** `codigo` de la API o, si no lo mandó ella, uno propio del front. */
  readonly codigo: string
  readonly status: number | null
  /** En `validacion`, qué campos están mal y por qué. */
  readonly campos: Record<string, string>

  constructor(
    codigo: string,
    mensaje = codigo,
    status: number | null = null,
    campos: Record<string, string> = {},
  ) {
    super(mensaje)
    this.name = 'ErrorApi'
    this.codigo = codigo
    this.status = status
    this.campos = campos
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
    throw new ErrorApi(
      deApi?.codigo ?? 'http',
      mensajeDe(deApi),
      response.status,
      camposDe(deApi),
    )
  }
  return data as T
}

function camposDe(error: Partial<CuerpoError['error']> | undefined): Record<string, string> {
  const campos = error?.codigo === 'validacion' ? error.detalle?.campos : undefined
  return typeof campos === 'object' && campos !== null ? (campos as Record<string, string>) : {}
}

/** En los datos inválidos, el motivo concreto está en `detalle.campos`. */
function mensajeDe(error: Partial<CuerpoError['error']> | undefined): string | undefined {
  const motivos = Object.values(camposDe(error))
  return motivos.length > 0 ? motivos.join(' ') : error?.mensaje
}
