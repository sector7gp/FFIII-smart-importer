import type { Categoria, Cuenta, Movimiento } from '../api/esquema'
import { formatearFecha } from '../formato/formato'
import { Importe } from '../formato/Importe'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { Clasificacion } from './Clasificacion'
import { esAjuste, esPosibleTransferencia, useCorregir } from './plan'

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
  const t = useTextos()
  const { subidaId, movimiento, nombreCuenta } = props
  const corregir = useCorregir(subidaId, movimiento.id)
  const { descripcion, estado, cuota } = movimiento
  const ajuste = esAjuste(movimiento)
  const editable =
    props.editable && estado !== 'duplicado' && !movimiento.cargado && !ajuste

  const accion = estado === 'excluido' ? t.movimiento.incluir : t.movimiento.excluir

  return (
    <tr className={estado === 'nuevo' ? undefined : 'atenuada'}>
      <td>{formatearFecha(movimiento.fecha)}</td>
      <th scope="row">
        {descripcion}
        {ajuste && <small>{t.movimiento.ajuste}</small>}
        {cuota !== null && <small>{t.movimiento.cuota(cuota)}</small>}
        {editable && estado === 'nuevo' && esPosibleTransferencia(movimiento) && (
          <small>{t.movimiento.posibleTransferencia}</small>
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
      <td>{movimiento.cargado ? t.movimiento.cargado : t.estadosMovimiento[estado]}</td>
      <td>
        {editable && (
          <button
            type="button"
            aria-label={`${accion} ${descripcion}`}
            onClick={() => corregir.mutate({ excluido: estado !== 'excluido' })}
            disabled={corregir.isPending}
          >
            {accion}
          </button>
        )}
        {corregir.isError && (
          <small className="error" role="alert">
            {textoError(t, corregir.error)}
          </small>
        )}
      </td>
    </tr>
  )
}
