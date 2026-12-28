import { Link } from 'react-router'
import { AvisoError } from '../componentes/AvisoError'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { FilaSubida } from '../subidas/FilaSubida'
import { useCuentas, useNombreCuenta, useSubidas } from '../subidas/subidas'
import { ZonaArchivos } from '../subidas/ZonaArchivos'

export function Subir() {
  const t = useTextos()
  const cuentas = useCuentas()
  const sinCuentas = cuentas.data?.every(({ formatos }) => formatos.length === 0)
  return (
    <>
      <h1>{t.subir.titulo}</h1>
      {sinCuentas ? (
        <p>
          {t.subir.sinCuentas} <Link to="/cuentas">{t.subir.irACuentas}</Link>
        </p>
      ) : (
        <ZonaArchivos />
      )}
      <h2>{t.subir.pendientes}</h2>
      <Pendientes />
    </>
  )
}

function Pendientes() {
  const t = useTextos()
  const subidas = useSubidas()
  const nombreCuenta = useNombreCuenta()
  const pendientes = subidas.data?.filter(({ estado }) => estado !== 'cargado')

  return (
    <>
      {subidas.isPending && <p role="status">{t.comun.cargando}</p>}
      {subidas.isError && (
        <AvisoError mensaje={textoError(t, subidas.error)} onReintentar={() => subidas.refetch()} />
      )}
      {pendientes?.length === 0 && <p>{t.subir.sinPendientes}</p>}
      {pendientes !== undefined && pendientes.length > 0 && (
        <div className="tabla">
          <table>
            <thead>
              <tr>
                <th scope="col">{t.columnas.archivo}</th>
                <th scope="col">{t.columnas.formato}</th>
                <th scope="col">{t.columnas.cuenta}</th>
                <th scope="col">{t.columnas.periodo}</th>
                <th scope="col">{t.columnas.controlSaldo}</th>
                <th scope="col">{t.columnas.estado}</th>
                <th scope="col">{t.columnas.acciones}</th>
              </tr>
            </thead>
            <tbody>
              {pendientes.map((subida) => (
                <FilaSubida key={subida.id} subida={subida} nombreCuenta={nombreCuenta} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
