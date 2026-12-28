// Nombres cortos para los tipos de `generado.ts` (`npm run api:tipos`).
import type { components, paths as Generados } from './generado'
import type { PathsV05 } from './v05'

export type { Yo } from './v05'

export type paths = Generados & PathsV05

type Esquemas = components['schemas']

export type CuerpoError = Esquemas['RespuestaError']
export type Cuenta = Esquemas['CuentaUsuario']
export type Moneda = Cuenta['moneda']
export type Categoria = Esquemas['CategoriaFF3']
/** El OpenAPI da por opcionales los campos que pueden ser `null`, pero vienen siempre (docs/api.md). */
export type Subida = Required<Esquemas['Subida']>
export type EstadoSubida = Subida['estado']
export type Resumen = Esquemas['Resumen']
export type Resultado = Esquemas['Resultado']
export type Lote = Esquemas['LoteSubida']
export type Movimiento = Esquemas['MovimientoPlan']
export type CambioMovimiento = Partial<Esquemas['Correccion']>

export interface Plan {
  subida: Subida
  movimientos: Movimiento[]
}
