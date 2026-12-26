// Tipos de la API. Los de los endpoints que ya existen salen de `generado.ts` (`npm run api:tipos`);
// los demás están escritos a mano según docs/api.md v0.2, con la misma forma. Cuando el backend
// publica un endpoint, se regenera el archivo y se borra de acá su versión a mano.
import type { components, paths as Generados } from './generado'

type Esquemas = components['schemas']

export type Cuenta = Esquemas['CuentaUsuario']
export type Categoria = Esquemas['CategoriaFF3']
export type CuerpoError = Esquemas['RespuestaError']
export type Moneda = Cuenta['moneda']

export type EstadoSubida =
  | 'detectando'
  | 'requiere_cuenta'
  | 'listo_para_revisar'
  | 'cargando'
  | 'cargado'
  | 'rechazado'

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

interface Json<T> {
  content: { 'application/json': T }
}

interface SinContenido {
  content?: never
}

export type paths = Generados & Pendientes

interface Pendientes {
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
