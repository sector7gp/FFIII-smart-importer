import type { CambioMovimiento, Categoria, Cuenta, Movimiento } from '../api/esquema'
import type { useCorregir } from './plan'

const ORIGENES: Record<NonNullable<Movimiento['categoria_origen']>, string> = {
  regla: 'Regla',
  cache: 'Caché',
  haiku: 'Haiku',
  manual: 'Manual',
}

// Valores del desplegable: '' saca lo que haya; el prefijo distingue categorías de cuentas.
const CATEGORIA = 'categoria:'
const CUENTA = 'cuenta:'
const SIN_CUENTA = 'sin_cuenta'

function valorDe(movimiento: Movimiento): string {
  const { tipo, categoria, contraparte } = movimiento
  if (tipo === 'transferencia') return contraparte === null ? SIN_CUENTA : CUENTA + contraparte
  return categoria === null ? '' : CATEGORIA + categoria
}

function valorDeCambio({ categoria, contraparte }: CambioMovimiento): string | undefined {
  if (contraparte !== undefined) return contraparte === null ? '' : CUENTA + contraparte
  if (categoria !== undefined) return categoria === null ? '' : CATEGORIA + categoria
  return undefined
}

interface Props {
  movimiento: Movimiento
  editable: boolean
  categorias: Categoria[] | undefined
  contrapartes: Cuenta[]
  nombreCuenta: (clave: string) => string
  corregir: ReturnType<typeof useCorregir>
}

/** Categoría de un movimiento o, si es una transferencia, la otra cuenta. */
export function Clasificacion(props: Props) {
  const { movimiento, editable, corregir } = props
  const { descripcion, categoria, categoria_origen: origen, contraparte } = movimiento
  const esTransferencia = movimiento.tipo === 'transferencia'

  if (!editable) {
    if (esTransferencia) {
      return `Transferencia${contraparte === null ? '' : `: ${props.nombreCuenta(contraparte)}`}`
    }
    return (
      <>
        {categoria ?? 'Sin categoría'}
        {origen !== null && <small>{ORIGENES[origen]}</small>}
      </>
    )
  }

  function elegir(valor: string) {
    if (valor.startsWith(CUENTA)) corregir.mutate({ contraparte: valor.slice(CUENTA.length) })
    else if (valor.startsWith(CATEGORIA)) {
      corregir.mutate({ categoria: valor.slice(CATEGORIA.length) })
    } else corregir.mutate(esTransferencia ? { contraparte: null } : { categoria: null })
  }

  // Mientras se guarda se ve lo elegido; si falla, vuelve lo que había.
  const enviado = corregir.isPending ? valorDeCambio(corregir.variables) : undefined

  // Lo que ya tiene el movimiento se ofrece siempre, aunque no se hayan podido leer las listas.
  const categorias = props.categorias?.map(({ nombre }) => nombre) ?? []
  if (categoria !== null && !categorias.includes(categoria)) categorias.unshift(categoria)
  const cuentas = props.contrapartes.map(({ clave }) => clave)
  if (contraparte !== null && !cuentas.includes(contraparte)) cuentas.unshift(contraparte)

  return (
    <>
      <select
        aria-label={`Categoría de ${descripcion}`}
        value={enviado ?? valorDe(movimiento)}
        onChange={(evento) => elegir(evento.target.value)}
        disabled={corregir.isPending || (!esTransferencia && props.categorias === undefined)}
      >
        {esTransferencia ? (
          <>
            {contraparte === null && (
              <option value={SIN_CUENTA} disabled>
                Elegir cuenta…
              </option>
            )}
            <option value="">No es transferencia</option>
          </>
        ) : (
          <>
            <option value="">Sin categoría</option>
            {categorias.map((nombre) => (
              <option key={nombre} value={CATEGORIA + nombre}>
                {nombre}
              </option>
            ))}
          </>
        )}
        <optgroup label="Transferencia con">
          {cuentas.map((clave) => (
            <option key={clave} value={CUENTA + clave}>
              {props.nombreCuenta(clave)}
            </option>
          ))}
        </optgroup>
      </select>
      {esTransferencia && <small>Transferencia</small>}
      {origen !== null && <small>{ORIGENES[origen]}</small>}
      {origen === 'haiku' && (
        <button
          type="button"
          aria-label={`Confirmar categoría de ${descripcion}`}
          // Mandar la misma categoría la deja confirmada para ese comercio.
          onClick={() => corregir.mutate({ categoria })}
          disabled={corregir.isPending}
        >
          Confirmar
        </button>
      )}
    </>
  )
}
