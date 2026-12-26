import { useState } from 'react'
import { Link, useParams } from 'react-router'
import type { Plan } from '../api/esquema'
import { Carga } from '../carga/Carga'
import { AvisoError } from '../componentes/AvisoError'
import { formatearPeriodo } from '../formato/formato'
import { FilaMovimiento } from '../plan/FilaMovimiento'
import { cumpleFiltro, useCategorias, usePlan, type Filtro } from '../plan/plan'
import { ResumenPlan } from '../plan/ResumenPlan'
import { ControlSaldo } from '../subidas/ControlSaldo'
import { useCuentas, useNombreCuenta } from '../subidas/subidas'
import estilos from './Revisar.module.css'

const FILTROS: [Filtro, string][] = [
  ['todos', 'Todos'],
  ['nuevo', 'Nuevos'],
  ['duplicado', 'Duplicados'],
  ['excluido', 'Excluidos'],
  ['sin_categoria', 'Sin categoría'],
]

export function Revisar() {
  const { id = '' } = useParams()
  const plan = usePlan(id)
  const cargado = plan.data?.subida.estado === 'cargado'

  return (
    <>
      {cargado ? (
        <Link to="/historial">Volver al Historial</Link>
      ) : (
        <Link to="/subir">Volver a Subir</Link>
      )}
      <h1 className={estilos.titulo}>
        {cargado ? 'Movimientos cargados' : 'Revisar movimientos'}
      </h1>
      {plan.isPending && (
        <p role="status">Buscando duplicados y categorías. Puede tardar unos segundos…</p>
      )}
      {plan.isError && (
        <AvisoError mensaje={plan.error.message} onReintentar={() => plan.refetch()} />
      )}
      {plan.data && <Detalle plan={plan.data} />}
    </>
  )
}

function Detalle({ plan: { subida, movimientos } }: { plan: Plan }) {
  const [filtro, setFiltro] = useState<Filtro>('todos')
  const categorias = useCategorias()
  const cuentas = useCuentas()
  const nombreCuenta = useNombreCuenta()
  const contrapartes = cuentas.data?.filter(({ clave }) => clave !== subida.cuenta) ?? []
  const visibles = movimientos.filter((movimiento) => cumpleFiltro(movimiento, filtro))

  return (
    <>
      <p className={estilos.datos}>
        <strong>{subida.archivo}</strong>
        {subida.cuenta !== null && <span>{nombreCuenta(subida.cuenta)}</span>}
        <span>{formatearPeriodo(subida.periodo)}</span>
      </p>
      <div>
        Control de saldo: <ControlSaldo subida={subida} />
      </div>
      {subida.resumen && <ResumenPlan resumen={subida.resumen} />}
      <Carga subida={subida} movimientos={movimientos} nombreCuenta={nombreCuenta} />
      {categorias.isError && (
        <AvisoError
          mensaje={`No se pudieron leer las categorías: ${categorias.error.message}`}
          onReintentar={() => categorias.refetch()}
        />
      )}
      {cuentas.isError && (
        <AvisoError
          mensaje={`No se pudieron leer las cuentas: ${cuentas.error.message}`}
          onReintentar={() => cuentas.refetch()}
        />
      )}
      <div className={estilos.filtros} role="group" aria-label="Filtrar movimientos">
        {FILTROS.map(([valor, nombre]) => (
          <button
            key={valor}
            type="button"
            aria-pressed={filtro === valor}
            onClick={() => setFiltro(valor)}
          >
            {valor === 'nuevo' && subida.estado === 'cargado' ? 'Cargados' : nombre}
          </button>
        ))}
      </div>
      {visibles.length === 0 ? (
        <p>
          {movimientos.length === 0
            ? 'El archivo no tiene movimientos.'
            : 'No hay movimientos con este filtro.'}
        </p>
      ) : (
        <div className="tabla">
          <table>
            <thead>
              <tr>
                <th scope="col">Fecha</th>
                <th scope="col">Descripción</th>
                <th scope="col" className="numero">
                  Importe
                </th>
                <th scope="col">Categoría</th>
                <th scope="col">Estado</th>
                <th scope="col">Acciones</th>
              </tr>
            </thead>
            <tbody>
              {visibles.map((movimiento) => (
                <FilaMovimiento
                  key={movimiento.id}
                  subidaId={subida.id}
                  movimiento={movimiento}
                  editable={subida.estado === 'listo_para_revisar'}
                  categorias={categorias.data}
                  contrapartes={contrapartes}
                  nombreCuenta={nombreCuenta}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
