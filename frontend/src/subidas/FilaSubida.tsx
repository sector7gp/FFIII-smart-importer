import type { FormEvent } from 'react'
import { Link } from 'react-router'
import type { Subida } from '../api/esquema'
import { seDeshizo } from '../carga/lotes'
import { formatearFecha } from '../formato/formato'
import { Periodo } from '../formato/Periodo'
import { textoError, textoRechazo } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { ControlSaldo } from './ControlSaldo'
import { useAsignarCuenta, useDescartar } from './subidas'

interface Props {
  subida: Subida
  nombreCuenta: (clave: string) => string
}

export function FilaSubida({ subida, nombreCuenta }: Props) {
  const t = useTextos()
  const descartar = useDescartar(subida.id)
  const { archivo, estado, formato, subida_anterior: anterior } = subida
  // La API no deja descartar una subida con movimientos ya cargados.
  const sePuedeDescartar = estado !== 'cargando' && !subida.resultado?.cargados

  function confirmarDescarte() {
    if (window.confirm(t.subir.confirmarDescarte(archivo))) {
      descartar.mutate(undefined)
    }
  }

  return (
    <tr>
      <th scope="row">
        {archivo}
        {anterior && (
          <small>
            {t.subir.yaSubido(formatearFecha(anterior.creada), t.estadosSubida[anterior.estado])}
            {anterior.estado === 'cargado' && ` ${t.subir.yaCargado}`}
          </small>
        )}
      </th>
      <td>{formato === null ? '—' : (t.formatos[formato] ?? formato)}</td>
      <td>
        {estado === 'requiere_cuenta' ? (
          <ElegirCuenta subida={subida} nombreCuenta={nombreCuenta} />
        ) : subida.cuenta === null ? (
          '—'
        ) : (
          <>
            {nombreCuenta(subida.cuenta)}
            {subida.cuenta_asignada_por === 'formato' && (
              <small>{t.subir.asignadaPorFormato}</small>
            )}
          </>
        )}
      </td>
      <td>
        <Periodo periodo={subida.periodo} />
      </td>
      <td>
        <ControlSaldo subida={subida} />
      </td>
      <td>
        <span className={estado === 'rechazado' ? 'error' : undefined}>{t.estadosSubida[estado]}</span>
        {estado === 'listo_para_revisar' && subida.resultado && (
          <small className={seDeshizo(subida) ? undefined : 'error'}>
            {seDeshizo(subida) ? t.subir.cargaDeshecha : t.subir.cargaIncompleta}
          </small>
        )}
        {subida.motivo_rechazo && <small>{textoRechazo(t, subida.motivo_rechazo)}</small>}
      </td>
      <td>
        {(estado === 'listo_para_revisar' || estado === 'cargando') && (
          <Link to={`/revisar/${subida.id}`} aria-label={t.subir.revisarArchivo(archivo)}>
            {t.subir.revisar}
          </Link>
        )}{' '}
        {sePuedeDescartar && (
          <button
            type="button"
            aria-label={t.subir.descartarArchivo(archivo)}
            onClick={confirmarDescarte}
            disabled={descartar.isPending}
          >
            {t.subir.descartar}
          </button>
        )}
        {descartar.isError && (
          <small className="error" role="alert">
            {textoError(t, descartar.error)}
          </small>
        )}
      </td>
    </tr>
  )
}

function ElegirCuenta({ subida, nombreCuenta }: Props) {
  const t = useTextos()
  const asignar = useAsignarCuenta(subida.id)

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    asignar.mutate(String(new FormData(evento.currentTarget).get('cuenta')))
  }

  return (
    <form onSubmit={enviar}>
      <select name="cuenta" aria-label={t.subir.cuentaDe(subida.archivo)} defaultValue="" required>
        <option value="" disabled>
          {t.comun.elegirCuenta}
        </option>
        {subida.cuentas_posibles.map((clave) => (
          <option key={clave} value={clave}>
            {nombreCuenta(clave)}
          </option>
        ))}
      </select>{' '}
      <button type="submit" disabled={asignar.isPending}>
        {t.subir.asignar}
      </button>
      {asignar.isError && (
        <small className="error" role="alert">
          {textoError(t, asignar.error)}
        </small>
      )}
    </form>
  )
}
