import type { CambioMovimiento, Categoria, Cuenta, Movimiento } from '../api/esquema'
import { useTextos } from '../i18n/idioma'
import { esPosibleTransferencia, type useCorregir } from './plan'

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
  const t = useTextos()
  const { movimiento, editable, corregir } = props
  const { descripcion, categoria, categoria_origen: origen, contraparte } = movimiento
  const esTransferencia = movimiento.tipo === 'transferencia'

  if (!editable) {
    if (esTransferencia) {
      return contraparte === null
        ? t.movimiento.transferencia
        : `${t.movimiento.transferencia}: ${props.nombreCuenta(contraparte)}`
    }
    return (
      <>
        {categoria ?? t.movimiento.sinCategoria}
        {origen !== null && <small>{t.origenes[origen]}</small>}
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
  const descartaTransferencia = !esTransferencia && corregir.variables?.contraparte === null
  const enviado =
    corregir.isPending && !descartaTransferencia ? valorDeCambio(corregir.variables) : undefined

  // Lo que ya tiene el movimiento se ofrece siempre, aunque no se hayan podido leer las listas.
  const categorias = props.categorias?.map(({ nombre }) => nombre) ?? []
  if (categoria !== null && !categorias.includes(categoria)) categorias.unshift(categoria)
  // El back solo acepta cuentas en la misma moneda: el extracto no dice cuánto salió en la otra.
  const cuentas = props.contrapartes
    .filter(({ moneda }) => moneda === movimiento.moneda)
    .map(({ clave }) => clave)
  if (contraparte !== null && !cuentas.includes(contraparte)) cuentas.unshift(contraparte)

  return (
    <>
      <select
        aria-label={t.movimiento.categoriaDe(descripcion)}
        value={enviado ?? valorDe(movimiento)}
        onChange={(evento) => elegir(evento.target.value)}
        disabled={corregir.isPending || (!esTransferencia && props.categorias === undefined)}
      >
        {esTransferencia ? (
          <>
            {contraparte === null && (
              <option value={SIN_CUENTA} disabled>
                {t.comun.elegirCuenta}
              </option>
            )}
            <option value="">{t.movimiento.noEsTransferencia}</option>
          </>
        ) : (
          <>
            <option value="">{t.movimiento.sinCategoria}</option>
            {categorias.map((nombre) => (
              <option key={nombre} value={CATEGORIA + nombre}>
                {nombre}
              </option>
            ))}
          </>
        )}
        {cuentas.length > 0 && (
          <optgroup label={t.movimiento.transferenciaCon}>
            {cuentas.map((clave) => (
              <option key={clave} value={CUENTA + clave}>
                {props.nombreCuenta(clave)}
              </option>
            ))}
          </optgroup>
        )}
      </select>
      {esTransferencia && <small>{t.movimiento.transferencia}</small>}
      {origen !== null && <small>{t.origenes[origen]}</small>}
      {esPosibleTransferencia(movimiento) && (
        <button
          type="button"
          aria-label={t.movimiento.noEsTransferenciaDe(descripcion)}
          onClick={() => corregir.mutate({ contraparte: null })}
          disabled={corregir.isPending}
        >
          {t.movimiento.noEsTransferencia}
        </button>
      )}
      {origen === 'haiku' && (
        <button
          type="button"
          aria-label={t.movimiento.confirmarCategoriaDe(descripcion)}
          // Mandar la misma categoría la deja confirmada para ese comercio.
          onClick={() => corregir.mutate({ categoria })}
          disabled={corregir.isPending}
        >
          {t.movimiento.confirmar}
        </button>
      )}
    </>
  )
}
