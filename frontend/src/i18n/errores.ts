import { ErrorApi } from '../api/cliente'
import type { Subida } from '../api/esquema'
import type { Textos } from './es'

/** Texto para mostrar de un error. Un `codigo` sin traducción usa el mensaje de la API. */
export function textoError(t: Textos, error: Error): string {
  if (!(error instanceof ErrorApi)) return error.message
  switch (error.codigo) {
    case 'sin_conexion':
      return t.errores.sinConexion
    case 'login_sin_sesion':
      return t.errores.loginSinSesion
    case 'limite_archivos':
      return t.errores.limiteArchivos
    case 'http':
      return t.errores.http(error.status ?? 0)
    case 'validacion': {
      const motivos = Object.keys(error.campos).map((campo) => t.camposApi[raiz(campo)])
      if (motivos.length > 0 && motivos.every(Boolean)) return motivos.join(' ')
      return t.erroresApi.validacion ?? error.message
    }
    default:
      return t.erroresApi[error.codigo] ?? error.message
  }
}

/** Los elementos de una lista llegan como `tarjetas.0` o `transferencias.0.match`. */
const raiz = (campo: string) => campo.split('.')[0]!

/** Qué está mal en un campo, para mostrarlo al lado. `null` si no es de ese campo. */
export function textoCampo(t: Textos, error: Error, campo: string): string | null {
  if (!(error instanceof ErrorApi)) return null
  const motivos = Object.entries(error.campos).filter(([nombre]) => raiz(nombre) === campo)
  if (motivos.length === 0) return null
  return t.camposApi[campo] ?? [...new Set(motivos.map(([, motivo]) => motivo))].join(' ')
}

export function textoRechazo(t: Textos, motivo: NonNullable<Subida['motivo_rechazo']>): string {
  return t.motivosRechazo[motivo.codigo] ?? motivo.mensaje
}
