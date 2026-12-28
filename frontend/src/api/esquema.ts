// Nombres cortos para los tipos de `generado.ts` (`npm run api:tipos`).
import type { components, paths as Generados } from './generado'
import type { PathsV06 } from './v06'

export type { Usuario, Yo } from './v06'

export type paths = Generados & PathsV06

type Esquemas = components['schemas']

export type CuerpoError = Esquemas['RespuestaError']
export type ConPasswordProvisoria = Esquemas['ConPasswordProvisoria']
export type Configuracion = Esquemas['Configuracion']
export type CuentaConfigurada = Esquemas['CuentaConfigurada']
export type CuentaDisponible = Esquemas['CuentaDisponible']
export type DatosCuenta = Esquemas['CuentaEditada']
export type Formato = Esquemas['Formato']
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
