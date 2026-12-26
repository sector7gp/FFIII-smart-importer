import { useState } from 'react'
import type { Movimiento, Subida } from '../api/esquema'
import { cumpleFiltro, useCargar, useCorrigiendo } from '../plan/plan'
import estilos from './Carga.module.css'
import { ResultadoCarga } from './ResultadoCarga'

interface Props {
  subida: Subida
  movimientos: Movimiento[]
  nombreCuenta: (clave: string) => string
}

export function Carga({ subida, movimientos, nombreCuenta }: Props) {
  const { estado, resultado } = subida

  if (estado === 'cargando') {
    return (
      <section className={estilos.panel}>
        <p role="status">Cargando en Firefly… Podés salir de esta página: la carga sigue sola.</p>
      </section>
    )
  }

  return (
    <>
      {resultado && (
        <ResultadoCarga estado={estado} resultado={resultado} movimientos={movimientos} />
      )}
      {estado === 'listo_para_revisar' && (
        <IniciarCarga subida={subida} movimientos={movimientos} nombreCuenta={nombreCuenta} />
      )}
    </>
  )
}

function IniciarCarga({ subida, movimientos, nombreCuenta }: Props) {
  const cargar = useCargar(subida.id)
  const corrigiendo = useCorrigiendo(subida.id)
  const [confirmando, setConfirmando] = useState(false)

  const porCargar = movimientos.filter(({ estado, cargado }) => estado === 'nuevo' && !cargado)
  const sinCategoria = porCargar.filter((m) => cumpleFiltro(m, 'sin_categoria')).length

  if (porCargar.length === 0) return <p>No hay movimientos nuevos para cargar.</p>

  if (!confirmando) {
    return (
      <p>
        <button type="button" className="principal" onClick={() => setConfirmando(true)}>
          {subida.resultado ? 'Reintentar la carga' : 'Cargar en Firefly'}
        </button>
      </p>
    )
  }

  return (
    <section className={estilos.panel} aria-labelledby="confirmar-carga">
      <h2 id="confirmar-carga">
        ¿Cargar {contar(porCargar.length, 'movimiento', 'movimientos')} en Firefly?
      </h2>
      <p>
        {subida.cuenta !== null && (
          <>
            Van a la cuenta <strong>{nombreCuenta(subida.cuenta)}</strong>.{' '}
          </>
        )}
        Una vez cargados, solo se pueden cambiar o borrar en Firefly.
      </p>
      {sinCategoria > 0 && (
        <p>
          {sinCategoria === 1 ? 'Hay 1 sin categoría' : `Hay ${sinCategoria} sin categoría`}: se{' '}
          {sinCategoria === 1 ? 'carga' : 'cargan'} igual.
        </p>
      )}
      {cargar.isError && (
        <p className="error" role="alert">
          {cargar.error.message}
        </p>
      )}
      <div className={estilos.acciones}>
        {/* El foco queda en Cancelar: un Enter de más no carga nada. */}
        <button
          type="button"
          autoFocus
          onClick={() => setConfirmando(false)}
          disabled={cargar.isPending}
        >
          Cancelar
        </button>
        <button
          type="button"
          className="principal"
          onClick={() => cargar.mutate()}
          disabled={cargar.isPending || corrigiendo}
        >
          Sí, cargar
        </button>
        {corrigiendo && <span role="status">Guardando correcciones…</span>}
      </div>
    </section>
  )
}

function contar(cantidad: number, singular: string, plural: string) {
  return `${cantidad} ${cantidad === 1 ? singular : plural}`
}
