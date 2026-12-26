// TODO contrato: provisorio, armado con PLAN.md §15.1 porque docs/api.md todavía no existe.
// Tiene la forma que genera openapi-typescript: se reemplaza por el archivo generado desde
// /openapi.json. Lo que PLAN.md no define y acá se supone: la respuesta de /api/me
// y el 401 cuando no hay sesión o las credenciales no son válidas.

interface CuerpoError {
  error: { codigo: string; mensaje: string; detalle?: Record<string, unknown> }
}

interface RespuestaError {
  content: { 'application/json': CuerpoError }
}

interface SinContenido {
  content?: never
}

export interface paths {
  '/api/auth/login': {
    post: {
      requestBody: { content: { 'application/json': { usuario: string; password: string } } }
      responses: { 204: SinContenido; 401: RespuestaError }
    }
  }
  '/api/auth/logout': {
    post: {
      responses: { 204: SinContenido }
    }
  }
  '/api/me': {
    get: {
      responses: {
        200: { content: { 'application/json': { usuario: string } } }
        401: RespuestaError
      }
    }
  }
}
