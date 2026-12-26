import type { EstadoSubida, Movimiento, Resultado } from '../api/esquema'
import { formatearFecha, formatearMomento } from '../formato/formato'
import { Importe } from '../formato/Importe'
import { useTextos } from '../i18n/idioma'
import estilos from './Carga.module.css'
import { seDeshizo } from './lotes'

interface Props {
  estado: EstadoSubida
  resultado: Resultado
  movimientos: Movimiento[]
}

export function ResultadoCarga({ estado, resultado, movimientos }: Props) {
  const t = useTextos()
  const { finalizado, cargados, salteados, errores, lotes } = resultado
  const deshecha = seDeshizo({ estado, resultado })

  return (
    <section className={estilos.panel} aria-labelledby="resultado-carga">
      <h2 id="resultado-carga">
        {estado === 'cargado'
          ? t.carga.completa
          : deshecha
            ? t.carga.deshecha
            : t.carga.incompleta}
      </h2>
      <p role="status">
        {deshecha
          ? t.carga.deshechaAviso
          : t.carga.resultado(cargados, salteados, errores.length)}
      </p>
      {!deshecha && errores.length > 0 && (
        <ul>
          {errores.map(({ movimiento_id, mensaje }) => (
            <li key={movimiento_id}>
              <NombreMovimiento movimiento={movimientos.find(({ id }) => id === movimiento_id)} />
              <span className="error">{mensaje}</span>
            </li>
          ))}
        </ul>
      )}
      {lotes.length > 0 && (
        <>
          {t.carga.lotes}:
          <ul>
            {lotes.map((lote) => (
              <li key={lote.lote_id}>
                {t.carga.lote(`ff3imp:${lote.lote_id}`, lote.cargados)}
                {lote.revertido !== null &&
                  ` (${t.carga.loteDeshecho(formatearMomento(lote.revertido))})`}
              </li>
            ))}
          </ul>
        </>
      )}
      <small>{t.carga.ultimoIntento(formatearMomento(finalizado))}</small>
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
