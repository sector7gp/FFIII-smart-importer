// Provisorio: docs/api.md v0.1 escrito a mano, solo con los endpoints que ya se usan.
// Tiene la forma que genera openapi-typescript: se reemplaza por el archivo generado
// cuando el backend publique /openapi.json.

export type Moneda = 'ARS' | 'USD'

export type EstadoSubida =
  | 'detectando'
  | 'requiere_cuenta'
  | 'listo_para_revisar'
  | 'cargando'
  | 'cargado'
  | 'rechazado'

export interface Cuenta {
  clave: string
  nombre: string
  moneda: Moneda
  formatos: string[]
}

export interface ControlSaldo {
  moneda: Moneda
  saldo_anterior: string
  movimientos: string
  saldo_actual: string
  diferencia: string
  cierra: boolean
}

export interface Resumen {
  total: number
  nuevos: number
  duplicados: number
  excluidos: number
  transferencias: number
  sin_categoria: number
  totales: { moneda: Moneda; entradas: string; salidas: string }[]
}

export interface Resultado {
  finalizado: string
  cargados: number
  salteados: number
  errores: { movimiento_id: string; mensaje: string }[]
}

export interface Subida {
  id: string
  archivo: string
  creada: string
  estado: EstadoSubida
  motivo_rechazo: { codigo: string; mensaje: string } | null
  formato: string | null
  cuenta: string | null
  cuentas_posibles: string[]
  periodo: { desde: string; hasta: string } | null
  control_saldo: ControlSaldo[] | null
  resumen: Resumen | null
  subida_anterior: { id: string; creada: string; estado: EstadoSubida } | null
  resultado: Resultado | null
}

export interface Categoria {
  id: string
  nombre: string
}

export interface Movimiento {
  id: string
  fecha: string
  descripcion: string
  importe: string
  moneda: Moneda
  cuota: string | null
  tipo: 'gasto' | 'ingreso' | 'transferencia'
  contraparte: string | null
  categoria: string | null
  categoria_origen: 'regla' | 'cache' | 'haiku' | 'manual' | null
  estado: 'nuevo' | 'duplicado' | 'excluido'
  flags: string[]
  cargado: boolean
}

export interface Plan {
  subida: Subida
  movimientos: Movimiento[]
}

export interface CambioMovimiento {
  categoria?: string | null
  excluido?: boolean
  contraparte?: string | null
}

export interface CuerpoError {
  error: { codigo: string; mensaje: string; detalle: Record<string, unknown> }
}

interface Json<T> {
  content: { 'application/json': T }
}

interface SinContenido {
  content?: never
}

export interface paths {
  '/api/auth/login': {
    post: {
      requestBody: Json<{ usuario: string; password: string }>
      responses: { 200: Json<{ usuario: string }>; default: Json<CuerpoError> }
    }
  }
  '/api/auth/logout': {
    post: {
      responses: { 204: SinContenido; default: Json<CuerpoError> }
    }
  }
  '/api/me': {
    get: {
      responses: { 200: Json<{ usuario: string }>; default: Json<CuerpoError> }
    }
  }
  '/api/cuentas': {
    get: {
      responses: { 200: Json<{ cuentas: Cuenta[] }>; default: Json<CuerpoError> }
    }
  }
  '/api/categorias': {
    get: {
      responses: { 200: Json<{ categorias: Categoria[] }>; default: Json<CuerpoError> }
    }
  }
  '/api/subidas': {
    get: {
      responses: { 200: Json<{ subidas: Subida[] }>; default: Json<CuerpoError> }
    }
    post: {
      requestBody: { content: { 'multipart/form-data': { archivos: File[] } } }
      responses: { 201: Json<{ subidas: Subida[] }>; default: Json<CuerpoError> }
    }
  }
  '/api/subidas/{id}': {
    delete: {
      parameters: { path: { id: string } }
      responses: { 204: SinContenido; default: Json<CuerpoError> }
    }
  }
  '/api/subidas/{id}/cuenta': {
    post: {
      parameters: { path: { id: string } }
      requestBody: Json<{ cuenta: string }>
      responses: { 200: Json<Subida>; default: Json<CuerpoError> }
    }
  }
  '/api/subidas/{id}/plan': {
    get: {
      parameters: { path: { id: string } }
      responses: { 200: Json<Plan>; default: Json<CuerpoError> }
    }
  }
  '/api/subidas/{id}/cargar': {
    post: {
      parameters: { path: { id: string } }
      responses: { 202: Json<Subida>; default: Json<CuerpoError> }
    }
  }
  '/api/subidas/{id}/movimientos/{mid}': {
    patch: {
      parameters: { path: { id: string; mid: string } }
      requestBody: Json<CambioMovimiento>
      responses: {
        200: Json<{ movimiento: Movimiento; resumen: Resumen }>
        default: Json<CuerpoError>
      }
    }
  }
}
