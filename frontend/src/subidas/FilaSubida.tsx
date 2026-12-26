import type { FormEvent } from 'react'
import { Link } from 'react-router'
import type { Subida } from '../api/esquema'
import { formatearFecha, formatearPeriodo } from '../formato/formato'
import { ControlSaldo } from './ControlSaldo'
import { useAsignarCuenta, useDescartar } from './subidas'
import { ESTADOS, nombreFormato } from './textos'

interface Props {
  subida: Subida
  nombreCuenta: (clave: string) => string
}

export function FilaSubida({ subida, nombreCuenta }: Props) {
  const descartar = useDescartar(subida.id)
  const { archivo, estado, subida_anterior: anterior } = subida
  // La API no deja descartar una subida con movimientos ya cargados.
  const sePuedeDescartar = estado !== 'cargando' && !subida.resultado?.cargados

  function confirmarDescarte() {
    if (window.confirm(`¿Descartar «${archivo}»? Se borra el archivo subido.`)) {
      descartar.mutate(undefined)
    }
  }

  return (
    <tr>
      <th scope="row">
        {archivo}
        {anterior && (
          <small>
            Ya lo habías subido el {formatearFecha(anterior.creada)} ({ESTADOS[anterior.estado]}).
            {anterior.estado === 'cargado' && ' Lo ya cargado va a salir como duplicado.'}
          </small>
        )}
      </th>
      <td>{nombreFormato(subida.formato)}</td>
      <td>
        {estado === 'requiere_cuenta' ? (
          <ElegirCuenta subida={subida} nombreCuenta={nombreCuenta} />
        ) : subida.cuenta === null ? (
          '—'
        ) : (
          nombreCuenta(subida.cuenta)
        )}
      </td>
      <td>
        {formatearPeriodo(subida.periodo)}
      </td>
      <td>
        <ControlSaldo subida={subida} />
      </td>
      <td>
        <span className={estado === 'rechazado' ? 'error' : undefined}>{ESTADOS[estado]}</span>
        {estado === 'listo_para_revisar' && subida.resultado && (
          <small className="error">
            La última carga no se completó. Entrá a Revisar para reintentar.
          </small>
        )}
        {subida.motivo_rechazo && <small>{subida.motivo_rechazo.mensaje}</small>}
      </td>
      <td>
        {(estado === 'listo_para_revisar' || estado === 'cargando') && (
          <Link to={`/revisar/${subida.id}`} aria-label={`Revisar ${archivo}`}>
            Revisar
          </Link>
        )}{' '}
        {sePuedeDescartar && (
          <button
            type="button"
            aria-label={`Descartar ${archivo}`}
            onClick={confirmarDescarte}
            disabled={descartar.isPending}
          >
            Descartar
          </button>
        )}
        {descartar.isError && (
          <small className="error" role="alert">
            {descartar.error.message}
          </small>
        )}
      </td>
    </tr>
  )
}

function ElegirCuenta({ subida, nombreCuenta }: Props) {
  const asignar = useAsignarCuenta(subida.id)

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    asignar.mutate(String(new FormData(evento.currentTarget).get('cuenta')))
  }

  return (
    <form onSubmit={enviar}>
      <select name="cuenta" aria-label={`Cuenta de ${subida.archivo}`} defaultValue="" required>
        <option value="" disabled>
          Elegir cuenta…
        </option>
        {subida.cuentas_posibles.map((clave) => (
          <option key={clave} value={clave}>
            {nombreCuenta(clave)}
          </option>
        ))}
      </select>{' '}
      <button type="submit" disabled={asignar.isPending}>
        Asignar
      </button>
      {asignar.isError && (
        <small className="error" role="alert">
          {asignar.error.message}
        </small>
      )}
    </form>
  )
}
