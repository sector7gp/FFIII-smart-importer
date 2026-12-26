import type { Resumen } from '../api/esquema'
import { Importe } from '../formato/Importe'
import { useTextos } from '../i18n/idioma'
import estilos from './ResumenPlan.module.css'

export function ResumenPlan({ resumen }: { resumen: Resumen }) {
  const t = useTextos()
  return (
    <dl className={estilos.resumen} aria-label={t.resumen.titulo}>
      <Dato nombre={t.resumen.nuevos}>{resumen.nuevos}</Dato>
      <Dato nombre={t.resumen.duplicados}>{resumen.duplicados}</Dato>
      <Dato nombre={t.resumen.excluidos}>{resumen.excluidos}</Dato>
      <Dato nombre={t.resumen.transferencias}>{resumen.transferencias}</Dato>
      <Dato nombre={t.resumen.sinCategoria}>{resumen.sin_categoria}</Dato>
      {resumen.totales.map(({ moneda, entradas, salidas }) => (
        <Dato key={moneda} nombre={t.resumen.nuevosEn(moneda)}>
          <div>
            {t.columnas.entradas} <Importe importe={entradas} moneda={moneda} />
          </div>
          <div>
            {t.columnas.salidas} <Importe importe={salidas} moneda={moneda} />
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
