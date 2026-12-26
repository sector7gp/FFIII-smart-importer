import { useState } from 'react'
import type { Movimiento, Subida } from '../api/esquema'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { cumpleFiltro, esPosibleTransferencia, useCargar, useCorrigiendo } from '../plan/plan'
import estilos from './Carga.module.css'
import { seDeshizo } from './lotes'
import { ResultadoCarga } from './ResultadoCarga'

interface Props {
  subida: Subida
  movimientos: Movimiento[]
  nombreCuenta: (clave: string) => string
}

export function Carga({ subida, movimientos, nombreCuenta }: Props) {
  const t = useTextos()
  const { estado, resultado } = subida

  if (estado === 'cargando') {
    return (
      <section className={estilos.panel}>
        <p role="status">{t.carga.enCurso}</p>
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
  const t = useTextos()
  const cargar = useCargar(subida.id)
  const corrigiendo = useCorrigiendo(subida.id)
  const [confirmando, setConfirmando] = useState(false)

  const porCargar = movimientos.filter(({ estado, cargado }) => estado === 'nuevo' && !cargado)
  const sinCategoria = porCargar.filter((m) => cumpleFiltro(m, 'sin_categoria')).length

  const posibles = porCargar.filter(esPosibleTransferencia).length

  if (porCargar.length === 0) return <p>{t.carga.nadaNuevo}</p>

  if (posibles === porCargar.length) return <p>{t.carga.posiblesTransferencias(posibles)}</p>

  if (!confirmando) {
    return (
      <p>
        <button type="button" className="principal" onClick={() => setConfirmando(true)}>
          {subida.resultado && !seDeshizo(subida) ? t.carga.reintentar : t.carga.cargar}
        </button>
      </p>
    )
  }

  return (
    <section className={estilos.panel} aria-labelledby="confirmar-carga">
      <h2 id="confirmar-carga">{t.carga.pregunta(porCargar.length - posibles)}</h2>
      <p>
        {subida.cuenta !== null && (
          <>
            {t.carga.destino} <strong>{nombreCuenta(subida.cuenta)}</strong>.{' '}
          </>
        )}
        {t.carga.aviso}
      </p>
      {sinCategoria > 0 && <p>{t.carga.sinCategoria(sinCategoria)}</p>}
      {posibles > 0 && <p>{t.carga.posiblesTransferencias(posibles)}</p>}
      {cargar.isError && (
        <p className="error" role="alert">
          {textoError(t, cargar.error)}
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
          {t.carga.cancelar}
        </button>
        <button
          type="button"
          className="principal"
          onClick={() => cargar.mutate()}
          disabled={cargar.isPending || corrigiendo}
        >
          {t.carga.confirmar}
        </button>
        {corrigiendo && <span role="status">{t.carga.guardando}</span>}
      </div>
    </section>
  )
}
