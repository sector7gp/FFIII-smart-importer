// Tipos de la API. Los de los endpoints que ya existen salen de `generado.ts` (`npm run api:tipos`);
// los demás están escritos a mano según docs/api.md v0.2, con la misma forma. Cuando el backend
// publica un endpoint, se regenera el archivo y se borra de acá su versión a mano.
import type { components, paths as Generados } from './generado'

type Esquemas = components['schemas']

export type Cuenta = Esquemas['CuentaUsuario']
export type Categoria = Esquemas['CategoriaFF3']
export type CuerpoError = Esquemas['RespuestaError']
export type Moneda = Cuenta['moneda']

export type Resumen = Esquemas['Resumen']
export type Resultado = Esquemas['Resultado']
export type EstadoSubida = Esquemas['Subida']['estado']
/** El OpenAPI da por opcionales los campos que pueden ser `null`, pero vienen siempre (docs/api.md). */
export type Subida = Required<Esquemas['Subida']>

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

export type paths = Generados & Pendientes

interface Pendientes {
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
