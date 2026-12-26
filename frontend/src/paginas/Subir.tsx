import { AvisoError } from '../componentes/AvisoError'
import { FilaSubida } from '../subidas/FilaSubida'
import { useNombreCuenta, useSubidas } from '../subidas/subidas'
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
  const nombreCuenta = useNombreCuenta()
  const pendientes = subidas.data?.filter(({ estado }) => estado !== 'cargado')

  return (
    <>
      {subidas.isPending && <p role="status">Cargando…</p>}
      {subidas.isError && (
        <AvisoError mensaje={subidas.error.message} onReintentar={() => subidas.refetch()} />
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
