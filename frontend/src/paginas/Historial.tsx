import { Link } from 'react-router'
import type { Subida } from '../api/esquema'
import { AvisoError } from '../componentes/AvisoError'
import { formatearMomento, formatearPeriodo } from '../formato/formato'
import { Importe } from '../formato/Importe'
import { useNombreCuenta, useSubidas } from '../subidas/subidas'
import { ESTADOS } from '../subidas/textos'

export function Historial() {
  const subidas = useSubidas()
  const nombreCuenta = useNombreCuenta()

  return (
    <>
      <h1>Historial</h1>
      {subidas.isPending && <p role="status">Cargando…</p>}
      {subidas.isError && (
        <AvisoError mensaje={subidas.error.message} onReintentar={() => subidas.refetch()} />
      )}
      {subidas.data?.length === 0 && (
        <p>
          Todavía no subiste ningún extracto. <Link to="/subir">Subir el primero</Link>
        </p>
      )}
      {subidas.data !== undefined && subidas.data.length > 0 && (
        <div className="tabla">
          <table>
            <thead>
              <tr>
                <th scope="col">Archivo</th>
                <th scope="col">Subido</th>
                <th scope="col">Cuenta</th>
                <th scope="col">Período</th>
                <th scope="col">Estado</th>
                <th scope="col">Movimientos</th>
                <th scope="col">Entradas</th>
                <th scope="col">Salidas</th>
                <th scope="col">Acciones</th>
              </tr>
            </thead>
            <tbody>
              {subidas.data.map((subida) => (
                <Fila key={subida.id} subida={subida} nombreCuenta={nombreCuenta} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

interface PropsFila {
  subida: Subida
  nombreCuenta: (clave: string) => string
}

function Fila({ subida, nombreCuenta }: PropsFila) {
  const { archivo, estado, cuenta, motivo_rechazo: motivo, resumen } = subida

  return (
    <tr>
      <th scope="row">{archivo}</th>
      <td>{formatearMomento(subida.creada)}</td>
      <td>{cuenta === null ? '—' : nombreCuenta(cuenta)}</td>
      <td>{formatearPeriodo(subida.periodo)}</td>
      <td>
        <span className={estado === 'rechazado' ? 'error' : undefined}>{ESTADOS[estado]}</span>
        {motivo && <small>{motivo.mensaje}</small>}
      </td>
      <td>
        <Movimientos subida={subida} />
      </td>
      {(['entradas', 'salidas'] as const).map((sentido) => (
        <td key={sentido}>
          {resumen === null
            ? '—'
            : resumen.totales.map((total) => (
                <div key={total.moneda}>
                  <Importe importe={total[sentido]} moneda={total.moneda} />
                </div>
              ))}
        </td>
      ))}
      <td>
        <Accion subida={subida} />
      </td>
    </tr>
  )
}

/** Lo que se cargó o, si todavía no se intentó, lo que hay para cargar. */
function Movimientos({ subida: { resultado, resumen } }: { subida: Subida }) {
  if (resultado) {
    const { cargados, salteados, errores } = resultado
    return (
      <>
        <div>Cargados: {cargados}</div>
        <div>Salteados: {salteados}</div>
        {errores.length > 0 && <div className="error">Con error: {errores.length}</div>}
      </>
    )
  }
  if (resumen) {
    return (
      <>
        <div>Nuevos: {resumen.nuevos}</div>
        <div>Duplicados: {resumen.duplicados}</div>
      </>
    )
  }
  return '—'
}

function Accion({ subida: { id, archivo, estado } }: { subida: Subida }) {
  switch (estado) {
    case 'cargado':
    case 'cargando':
      return (
        <Link to={`/revisar/${id}`} aria-label={`Ver ${archivo}`}>
          Ver
        </Link>
      )
    case 'listo_para_revisar':
      return (
        <Link to={`/revisar/${id}`} aria-label={`Revisar ${archivo}`}>
          Revisar
        </Link>
      )
    case 'requiere_cuenta':
      return (
        <Link to="/subir" aria-label={`Elegir la cuenta de ${archivo}`}>
          Elegir cuenta
        </Link>
      )
    default:
      return null
  }
}
