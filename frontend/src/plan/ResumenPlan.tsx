import type { Resumen } from '../api/esquema'
import { Importe } from '../formato/Importe'
import estilos from './ResumenPlan.module.css'

export function ResumenPlan({ resumen }: { resumen: Resumen }) {
  return (
    <dl className={estilos.resumen} aria-label="Resumen">
      <Dato nombre="Nuevos">{resumen.nuevos}</Dato>
      <Dato nombre="Duplicados">{resumen.duplicados}</Dato>
      <Dato nombre="Excluidos">{resumen.excluidos}</Dato>
      <Dato nombre="Transferencias">{resumen.transferencias}</Dato>
      <Dato nombre="Sin categoría">{resumen.sin_categoria}</Dato>
      {resumen.totales.map(({ moneda, entradas, salidas }) => (
        <Dato key={moneda} nombre={`A cargar en ${moneda}`}>
          <div>
            Entradas <Importe importe={entradas} moneda={moneda} />
          </div>
          <div>
            Salidas <Importe importe={salidas} moneda={moneda} />
          </div>
        </Dato>
      ))}
    </dl>
  )
}

function Dato({ nombre, children }: { nombre: string; children: React.ReactNode }) {
  return (
    <div>
      <dt>{nombre}</dt>
      <dd>{children}</dd>
    </div>
  )
}
