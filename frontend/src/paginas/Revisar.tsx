import { useState } from 'react'
import { Link, useParams } from 'react-router'
import type { Plan } from '../api/esquema'
import { Carga } from '../carga/Carga'
import { AvisoError } from '../componentes/AvisoError'
import { Periodo } from '../formato/Periodo'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { FilaMovimiento } from '../plan/FilaMovimiento'
import { cumpleFiltro, useCategorias, usePlan, type Filtro } from '../plan/plan'
import { CuentaAsignada } from '../plan/CuentaAsignada'
import { ResumenPlan } from '../plan/ResumenPlan'
import { ControlSaldo } from '../subidas/ControlSaldo'
import { useCuentas, useNombreCuenta } from '../subidas/subidas'
import estilos from './Revisar.module.css'

const FILTROS: Filtro[] = ['todos', 'nuevo', 'duplicado', 'excluido', 'sin_categoria']

export function Revisar() {
  const t = useTextos()
  const { id = '' } = useParams()
  const plan = usePlan(id)
  const cargado = plan.data?.subida.estado === 'cargado'

  return (
    <>
      {cargado ? (
        <Link to="/historial">{t.revisar.volverAlHistorial}</Link>
      ) : (
        <Link to="/subir">{t.revisar.volverASubir}</Link>
      )}
      <h1 className={estilos.titulo}>
        {cargado ? t.revisar.tituloCargado : t.revisar.titulo}
      </h1>
      {plan.isPending && <p role="status">{t.revisar.buscando}</p>}
      {plan.isError && (
        <AvisoError mensaje={textoError(t, plan.error)} onReintentar={() => plan.refetch()} />
      )}
      {/* Con otra cuenta es otro plan: no se arrastra nada de lo que había en pantalla. */}
      {plan.data && <Detalle key={plan.data.subida.cuenta} plan={plan.data} />}
    </>
  )
}

function Detalle({ plan: { subida, movimientos } }: { plan: Plan }) {
  const t = useTextos()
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
        <span><Periodo periodo={subida.periodo} /></span>
      </p>
      <CuentaAsignada subida={subida} nombreCuenta={nombreCuenta} />
      <div>
        {t.columnas.controlSaldo}: <ControlSaldo subida={subida} />
      </div>
      {subida.resumen && <ResumenPlan resumen={subida.resumen} />}
      <Carga subida={subida} movimientos={movimientos} nombreCuenta={nombreCuenta} />
      {categorias.isError && (
        <AvisoError
          mensaje={t.revisar.errorCategorias(textoError(t, categorias.error))}
          onReintentar={() => categorias.refetch()}
        />
      )}
      {cuentas.isError && (
        <AvisoError
          mensaje={t.revisar.errorCuentas(textoError(t, cuentas.error))}
          onReintentar={() => cuentas.refetch()}
        />
      )}
      <div className={estilos.filtros} role="group" aria-label={t.revisar.filtrar}>
        {FILTROS.map((valor) => (
          <button
            key={valor}
            type="button"
            aria-pressed={filtro === valor}
            onClick={() => setFiltro(valor)}
          >
            {valor === 'nuevo' && subida.estado === 'cargado'
              ? t.revisar.filtroCargados
              : t.filtros[valor]}
          </button>
        ))}
      </div>
      {visibles.length === 0 ? (
        <p>
          {movimientos.length === 0 ? t.revisar.sinMovimientos : t.revisar.sinResultados}
        </p>
      ) : (
        <div className="tabla">
          <table>
            <thead>
              <tr>
                <th scope="col">{t.columnas.fecha}</th>
                <th scope="col">{t.columnas.descripcion}</th>
                <th scope="col" className="numero">
                  {t.columnas.importe}
                </th>
                <th scope="col">{t.columnas.categoria}</th>
                <th scope="col">{t.columnas.estado}</th>
                <th scope="col">{t.columnas.acciones}</th>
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
