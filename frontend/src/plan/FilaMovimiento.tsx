import type { Categoria, Movimiento } from '../api/esquema'
import { formatearFecha } from '../formato/formato'
import { Importe } from '../formato/Importe'
import { useCorregir } from './plan'

const ESTADOS: Record<Movimiento['estado'], string> = {
  nuevo: 'Nuevo',
  duplicado: 'Duplicado',
  excluido: 'Excluido',
}

const ORIGENES: Record<NonNullable<Movimiento['categoria_origen']>, string> = {
  regla: 'Regla',
  cache: 'Caché',
  haiku: 'Haiku',
  manual: 'Manual',
}

interface Props {
  subidaId: string
  movimiento: Movimiento
  /** Si la subida admite correcciones. */
  editable: boolean
  /** `undefined` mientras no se pudieron leer. */
  categorias: Categoria[] | undefined
  nombreCuenta: (clave: string) => string
}

export function FilaMovimiento(props: Props) {
  const { subidaId, movimiento, nombreCuenta } = props
  const corregir = useCorregir(subidaId, movimiento.id)
  const { descripcion, estado, cuota, contraparte } = movimiento
  const editable = props.editable && estado !== 'duplicado' && !movimiento.cargado

  return (
    <tr className={estado === 'nuevo' ? undefined : 'atenuada'}>
      <td>{formatearFecha(movimiento.fecha)}</td>
      <th scope="row">
        {descripcion}
        {cuota !== null && <small>Cuota {cuota}</small>}
        {movimiento.flags.includes('posible_transferencia') && (
          <small>Posible transferencia</small>
        )}
      </th>
      <td className="numero">
        <Importe importe={movimiento.importe} moneda={movimiento.moneda} />
      </td>
      <td>
        {movimiento.tipo === 'transferencia' ? (
          `Transferencia${contraparte === null ? '' : `: ${nombreCuenta(contraparte)}`}`
        ) : (
          <CategoriaMovimiento
            movimiento={movimiento}
            editable={editable && estado === 'nuevo'}
            categorias={props.categorias}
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

function CategoriaMovimiento({
  movimiento: { descripcion, categoria, categoria_origen: origen },
  editable,
  categorias,
  corregir,
}: Pick<Props, 'editable' | 'categorias' | 'movimiento'> & {
  corregir: ReturnType<typeof useCorregir>
}) {
  const textoOrigen = origen !== null && <small>{ORIGENES[origen]}</small>

  if (!editable) {
    return (
      <>
        {categoria ?? 'Sin categoría'}
        {textoOrigen}
      </>
    )
  }

  // Mientras se guarda se ve lo elegido; si falla, vuelve lo que había.
  const enviada = corregir.isPending ? corregir.variables.categoria : undefined
  const elegida = enviada === undefined ? categoria : enviada
  const nombres = categorias?.map(({ nombre }) => nombre) ?? []
  if (elegida !== null && !nombres.includes(elegida)) nombres.unshift(elegida)

  return (
    <>
      <select
        aria-label={`Categoría de ${descripcion}`}
        value={elegida ?? ''}
        onChange={(evento) => corregir.mutate({ categoria: evento.target.value || null })}
        disabled={corregir.isPending || categorias === undefined}
      >
        <option value="">Sin categoría</option>
        {nombres.map((nombre) => (
          <option key={nombre}>{nombre}</option>
        ))}
      </select>
      {textoOrigen}
    </>
  )
}
