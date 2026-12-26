import type { EstadoSubida, Movimiento, Resultado } from '../api/esquema'
import { formatearFecha, formatearMomento } from '../formato/formato'
import { Importe } from '../formato/Importe'
import estilos from './Carga.module.css'

interface Props {
  estado: EstadoSubida
  resultado: Resultado
  movimientos: Movimiento[]
}

export function ResultadoCarga({ estado, resultado, movimientos }: Props) {
  const { finalizado, cargados, salteados, errores } = resultado

  return (
    <section className={estilos.panel} aria-labelledby="resultado-carga">
      <h2 id="resultado-carga">
        {estado === 'cargado' ? 'Cargado en Firefly' : 'La carga no se completó'}
      </h2>
      <p role="status">
        Cargados: {cargados}. Salteados (duplicados y excluidos): {salteados}. Con error:{' '}
        {errores.length}.
      </p>
      {errores.length > 0 && (
        <ul>
          {errores.map(({ movimiento_id, mensaje }) => (
            <li key={movimiento_id}>
              <NombreMovimiento movimiento={movimientos.find(({ id }) => id === movimiento_id)} />
              <span className="error">{mensaje}</span>
            </li>
          ))}
        </ul>
      )}
      <small>Último intento: {formatearMomento(finalizado)}</small>
    </section>
  )
}

function NombreMovimiento({ movimiento }: { movimiento: Movimiento | undefined }) {
  if (!movimiento) return null
  const { fecha, descripcion, importe, moneda } = movimiento
  return (
    <>
      {formatearFecha(fecha)} {descripcion} (<Importe importe={importe} moneda={moneda} />
      ):{' '}
    </>
  )
}
