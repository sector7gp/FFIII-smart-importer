import { FilaSubida } from '../subidas/FilaSubida'
import { useCuentas, useSubidas } from '../subidas/subidas'
import { ZonaArchivos } from '../subidas/ZonaArchivos'

export function Subir() {
  return (
    <>
      <h1>Subir extractos</h1>
      <ZonaArchivos />
      <h2>Pendientes</h2>
      <Pendientes />
    </>
  )
}

function Pendientes() {
  const subidas = useSubidas()
  const cuentas = useCuentas()
  const pendientes = subidas.data?.filter(({ estado }) => estado !== 'cargado')

  // Si Firefly no responde no hay nombres: se muestra la clave y se puede seguir igual.
  const nombreCuenta = (clave: string) =>
    cuentas.data?.find((cuenta) => cuenta.clave === clave)?.nombre ?? clave

  return (
    <>
      {subidas.isPending && <p role="status">Cargando…</p>}
      {subidas.isError && (
        <p className="error" role="alert">
          {subidas.error.message}{' '}
          <button type="button" onClick={() => subidas.refetch()}>
            Reintentar
          </button>
        </p>
      )}
      {pendientes?.length === 0 && <p>No hay extractos pendientes de cargar.</p>}
      {pendientes !== undefined && pendientes.length > 0 && (
        <div className="tabla">
          <table>
            <thead>
              <tr>
                <th scope="col">Archivo</th>
                <th scope="col">Formato</th>
                <th scope="col">Cuenta</th>
                <th scope="col">Período</th>
                <th scope="col">Control de saldo</th>
                <th scope="col">Estado</th>
                <th scope="col">Acciones</th>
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
