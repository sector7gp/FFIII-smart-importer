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
    default:
      return t.erroresApi[error.codigo] ?? error.message
  }
}

export function textoRechazo(t: Textos, motivo: NonNullable<Subida['motivo_rechazo']>): string {
  return t.motivosRechazo[motivo.codigo] ?? motivo.mensaje
}
