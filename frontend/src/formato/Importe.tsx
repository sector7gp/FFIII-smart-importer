import type { Moneda } from '../api/esquema'
import { formatearImporte } from './formato'

export function Importe({ importe, moneda }: { importe: string; moneda: Moneda }) {
  return (
    <span className={importe.startsWith('-') ? 'importe negativo' : 'importe'}>
      {formatearImporte(importe, moneda)}
    </span>
  )
}
