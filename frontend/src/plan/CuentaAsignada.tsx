import { useState, type FormEvent } from 'react'
import type { Subida } from '../api/esquema'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import estilos from './CuentaAsignada.module.css'
import { useCambiarCuenta, useCorrigiendo } from './plan'

interface Props {
  subida: Subida
  nombreCuenta: (clave: string) => string
}

/** Avisa si la cuenta se dedujo del formato y, si hay otra compatible, deja cambiarla. */
export function CuentaAsignada({ subida, nombreCuenta }: Props) {
  const t = useTextos()
  const [eligiendo, setEligiendo] = useState(false)
  const porFormato = subida.cuenta_asignada_por === 'formato'
  const editable = subida.estado === 'listo_para_revisar' && !subida.resultado?.cargados
  const sePuedeCambiar = editable && subida.cuentas_posibles.length > 1

  if (!porFormato && !sePuedeCambiar) return null

  return (
    <div className={estilos.cuenta}>
      {porFormato && (
        <p>
          <strong>{t.subir.asignadaPorFormato}.</strong>{' '}
          {editable && !sePuedeCambiar && t.revisar.cuentaUnica}
        </p>
      )}
      {sePuedeCambiar &&
        (eligiendo ? (
          <CambiarCuenta
            subida={subida}
            nombreCuenta={nombreCuenta}
            onCerrar={() => setEligiendo(false)}
          />
        ) : (
          <button type="button" onClick={() => setEligiendo(true)}>
            {t.revisar.cambiarCuenta}
          </button>
        ))}
    </div>
  )
}

function CambiarCuenta({ subida, nombreCuenta, onCerrar }: Props & { onCerrar: () => void }) {
  const t = useTextos()
  const cambiar = useCambiarCuenta(subida.id)
  const corrigiendo = useCorrigiendo(subida.id)

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    const cuenta = String(new FormData(evento.currentTarget).get('cuenta'))
    if (cuenta === subida.cuenta) onCerrar()
    else if (window.confirm(t.revisar.confirmarCambioCuenta(nombreCuenta(cuenta)))) {
      cambiar.mutate(cuenta)
    }
  }

  return (
    <form onSubmit={enviar}>
      <select
        name="cuenta"
        aria-label={t.subir.cuentaDe(subida.archivo)}
        defaultValue={subida.cuenta ?? undefined}
        disabled={cambiar.isPending}
      >
        {subida.cuentas_posibles.map((clave) => (
          <option key={clave} value={clave}>
            {nombreCuenta(clave)}
          </option>
        ))}
      </select>{' '}
      <button type="submit" disabled={cambiar.isPending || corrigiendo}>
        {t.revisar.guardarCuenta}
      </button>{' '}
      <button type="button" onClick={onCerrar} disabled={cambiar.isPending}>
        {t.carga.cancelar}
      </button>
      {cambiar.isError && (
        <p className="error" role="alert">
          {textoError(t, cambiar.error)}
        </p>
      )}
    </form>
  )
}
