import { Link } from 'react-router'
import type { Subida } from '../api/esquema'
import { AvisoError } from '../componentes/AvisoError'
import { formatearMomento } from '../formato/formato'
import { Importe } from '../formato/Importe'
import { Periodo } from '../formato/Periodo'
import { textoError, textoRechazo } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { useNombreCuenta, useSubidas } from '../subidas/subidas'

export function Historial() {
  const t = useTextos()
  const subidas = useSubidas()
  const nombreCuenta = useNombreCuenta()

  return (
    <>
      <h1>{t.historial.titulo}</h1>
      {subidas.isPending && <p role="status">{t.comun.cargando}</p>}
      {subidas.isError && (
        <AvisoError mensaje={textoError(t, subidas.error)} onReintentar={() => subidas.refetch()} />
      )}
      {subidas.data?.length === 0 && (
        <p>
          {t.historial.vacio} <Link to="/subir">{t.historial.subirPrimero}</Link>
        </p>
      )}
      {subidas.data !== undefined && subidas.data.length > 0 && (
        <div className="tabla">
          <table>
            <thead>
              <tr>
                <th scope="col">{t.columnas.archivo}</th>
                <th scope="col">{t.columnas.subido}</th>
                <th scope="col">{t.columnas.cuenta}</th>
                <th scope="col">{t.columnas.periodo}</th>
                <th scope="col">{t.columnas.estado}</th>
                <th scope="col">{t.columnas.movimientos}</th>
                <th scope="col">{t.columnas.entradas}</th>
                <th scope="col">{t.columnas.salidas}</th>
                <th scope="col">{t.columnas.acciones}</th>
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
  const t = useTextos()
  const { archivo, estado, cuenta, motivo_rechazo: motivo, resumen } = subida

  return (
    <tr>
      <th scope="row">
        {archivo}
        {subida.resultado?.lotes.map(({ lote_id: id, revertido }) => (
          <small key={id}>
            {revertido === null ? t.historial.lote(id) : t.historial.loteDeshecho(id)}
          </small>
        ))}
      </th>
      <td>{formatearMomento(subida.creada)}</td>
      <td>{cuenta === null ? '—' : nombreCuenta(cuenta)}</td>
      <td>
        <Periodo periodo={subida.periodo} />
      </td>
      <td>
        <span className={estado === 'rechazado' ? 'error' : undefined}>{t.estadosSubida[estado]}</span>
        {motivo && <small>{textoRechazo(t, motivo)}</small>}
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
  const t = useTextos()
  if (resultado) {
    const { cargados, salteados, errores } = resultado
    return (
      <>
        <div>{t.historial.cargados(cargados)}</div>
        <div>{t.historial.salteados(salteados)}</div>
        {errores.length > 0 && <div className="error">{t.historial.conError(errores.length)}</div>}
      </>
    )
  }
  if (resumen) {
    return (
      <>
        <div>{t.historial.nuevos(resumen.nuevos)}</div>
        <div>{t.historial.duplicados(resumen.duplicados)}</div>
      </>
    )
  }
  return '—'
}

function Accion({ subida: { id, archivo, estado } }: { subida: Subida }) {
  const t = useTextos()
  switch (estado) {
    case 'cargado':
    case 'cargando':
      return (
        <Link to={`/revisar/${id}`} aria-label={t.historial.verArchivo(archivo)}>
          {t.historial.ver}
        </Link>
      )
    case 'listo_para_revisar':
      return (
        <Link to={`/revisar/${id}`} aria-label={t.subir.revisarArchivo(archivo)}>
          {t.subir.revisar}
        </Link>
      )
    case 'requiere_cuenta':
      return (
        <Link to="/subir" aria-label={t.historial.elegirCuentaDe(archivo)}>
          {t.historial.elegirCuenta}
        </Link>
      )
    default:
      return null
  }
}
