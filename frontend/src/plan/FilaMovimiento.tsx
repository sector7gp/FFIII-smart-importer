import type { Categoria, Cuenta, Movimiento } from '../api/esquema'
import { formatearFecha } from '../formato/formato'
import { Importe } from '../formato/Importe'
import { Clasificacion } from './Clasificacion'
import { esAjuste, useCorregir } from './plan'

const ESTADOS: Record<Movimiento['estado'], string> = {
  nuevo: 'Nuevo',
  duplicado: 'Duplicado',
  excluido: 'Excluido',
}

interface Props {
  subidaId: string
  movimiento: Movimiento
  /** Si la subida admite correcciones. */
  editable: boolean
  /** `undefined` mientras no se pudieron leer. */
  categorias: Categoria[] | undefined
  /** Cuentas con las que puede haber una transferencia. */
  contrapartes: Cuenta[]
  nombreCuenta: (clave: string) => string
}

export function FilaMovimiento(props: Props) {
  const { subidaId, movimiento, nombreCuenta } = props
  const corregir = useCorregir(subidaId, movimiento.id)
  const { descripcion, estado, cuota } = movimiento
  const ajuste = esAjuste(movimiento)
  const editable =
    props.editable && estado !== 'duplicado' && !movimiento.cargado && !ajuste

  return (
    <tr className={estado === 'nuevo' ? undefined : 'atenuada'}>
      <td>{formatearFecha(movimiento.fecha)}</td>
      <th scope="row">
        {descripcion}
        {ajuste && <small>Automático: compensa los centavos de los consumos en dólares</small>}
        {cuota !== null && <small>Cuota {cuota}</small>}
        {movimiento.flags.includes('posible_transferencia') && (
          <small>Posible transferencia</small>
        )}
      </th>
      <td className="numero">
        <Importe importe={movimiento.importe} moneda={movimiento.moneda} />
      </td>
      <td>
        {ajuste ? (
          '—'
        ) : (
          <Clasificacion
            movimiento={movimiento}
            editable={editable && estado === 'nuevo'}
            categorias={props.categorias}
            contrapartes={props.contrapartes}
            nombreCuenta={nombreCuenta}
            corregir={corregir}
          />
        )}
      </td>
      <td>{movimiento.cargado ? 'Cargado' : ESTADOS[estado]}</td>
      <td>
        {editable && (
          <button
            type="button"
            aria-label={`${estado === 'excluido' ? 'Incluir' : 'Excluir'} ${descripcion}`}
            onClick={() => corregir.mutate({ excluido: estado !== 'excluido' })}
            disabled={corregir.isPending}
          >
            {estado === 'excluido' ? 'Incluir' : 'Excluir'}
          </button>
        )}
        {corregir.isError && (
          <small className="error" role="alert">
            {corregir.error.message}
          </small>
        )}
      </td>
    </tr>
  )
}
