import { useState, type FormEvent, type ReactNode } from 'react'
import { ErrorApi } from '../api/cliente'
import type {
  Configuracion,
  CuentaConfigurada,
  CuentaDisponible,
  DatosCuenta,
  Moneda,
} from '../api/esquema'
import { textoCampo, textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { datosDe, useGuardarCuenta } from './cuentas'
import estilos from './Cuentas.module.css'
import { ReglasTransferencia } from './ReglasTransferencia'

const VACIOS: DatosCuenta = {
  formatos: [],
  tarjetas: [],
  identificadores: [],
  pagos_desde: {},
  transferencias: [],
}

const MONEDAS: Moneda[] = ['ARS', 'USD']

/** Lo escrito, separado; si no se tocó, la lista original tal cual. */
function lista(texto: string, original: string[], union: string, separador: RegExp): string[] {
  if (texto === original.join(union)) return original
  return texto
    .split(separador)
    .map((parte) => parte.trim())
    .filter(Boolean)
}

interface Props {
  cuenta: CuentaConfigurada | CuentaDisponible
  configuracion: Configuracion
  onGuardada: () => void
  onCancelar: () => void
}

export function FormularioCuenta({ cuenta, configuracion, onGuardada, onCancelar }: Props) {
  const t = useTextos()
  const guardar = useGuardarCuenta(cuenta, onGuardada)
  const [inicial] = useState(() => ('clave' in cuenta ? datosDe(cuenta) : VACIOS))
  const [formatos, setFormatos] = useState(inicial.formatos)
  const [tarjetas, setTarjetas] = useState(inicial.tarjetas.join(', '))
  const [identificadores, setIdentificadores] = useState(inicial.identificadores.join('\n'))
  const [pagosDesde, setPagosDesde] = useState(inicial.pagos_desde)
  const [transferencias, setTransferencias] = useState(inicial.transferencias)

  const otras = configuracion.configuradas.filter(
    (otra) => !('clave' in cuenta) || otra.clave !== cuenta.clave,
  )
  const esTarjeta = configuracion.formatos.some(
    ({ formato, tarjeta }) => tarjeta && formatos.includes(formato),
  )

  const visibles = [
    'formatos',
    'identificadores',
    'transferencias',
    ...(esTarjeta ? ['tarjetas', 'pagos_desde'] : []),
  ]
  const error = guardar.error
  const campos = error instanceof ErrorApi ? Object.keys(error.campos) : []
  // Lo que no se puede mostrar al lado de un campo va junto al botón.
  const errorGeneral =
    error !== null &&
    (campos.length === 0 || campos.some((campo) => !visibles.includes(campo.split('.')[0]!)))
  const errorDe = (campo: string) => (
    <ErrorCampo id={`error-${campo}`}>{error && textoCampo(t, error, campo)}</ErrorCampo>
  )

  function enviar(evento: FormEvent) {
    evento.preventDefault()
    // Van todos los campos, también los que no se ven o no se tocaron.
    guardar.mutate({
      formatos,
      tarjetas: lista(tarjetas, inicial.tarjetas, ', ', /[\s,;]+/),
      identificadores: lista(identificadores, inicial.identificadores, '\n', /\n/),
      pagos_desde: pagosDesde,
      transferencias,
    })
  }

  return (
    <form className={estilos.formulario} onSubmit={enviar} aria-labelledby="titulo-cuenta">
      <h2 id="titulo-cuenta">
        {cuenta.nombre} ({cuenta.moneda})
      </h2>

      <fieldset aria-describedby="ayuda-formatos error-formatos">
        <legend>{t.cuentas.formatos}</legend>
        <small id="ayuda-formatos">{t.cuentas.ayudaFormatos}</small>
        {configuracion.formatos.map(({ formato, nombre }) => (
          <label key={formato} className={estilos.opcion}>
            <input
              type="checkbox"
              checked={formatos.includes(formato)}
              onChange={({ target }) =>
                setFormatos((elegidos) =>
                  target.checked
                    ? [...elegidos, formato]
                    : elegidos.filter((elegido) => elegido !== formato),
                )
              }
            />
            {t.nombresFormato[formato] ?? nombre}
          </label>
        ))}
        {errorDe('formatos')}
      </fieldset>

      {esTarjeta && (
        <>
          <label className={estilos.campo}>
            {t.cuentas.tarjetas}
            <input
              value={tarjetas}
              onChange={({ target }) => setTarjetas(target.value)}
              autoComplete="off"
              aria-describedby="ayuda-tarjetas error-tarjetas"
            />
            <small id="ayuda-tarjetas">{t.cuentas.ayudaTarjetas}</small>
            {errorDe('tarjetas')}
          </label>
          <fieldset aria-describedby="ayuda-pagos error-pagos_desde">
            <legend>{t.cuentas.pagosDesde}</legend>
            <small id="ayuda-pagos">{t.cuentas.ayudaPagos}</small>
            {MONEDAS.map((moneda) => (
              <label key={moneda} className={estilos.campo}>
                {t.cuentas.pagosEn(moneda)}
                <select
                  value={pagosDesde[moneda] ?? ''}
                  onChange={({ target }) =>
                    setPagosDesde((actuales) => {
                      const nuevos = { ...actuales, [moneda]: target.value }
                      if (!target.value) delete nuevos[moneda]
                      return nuevos
                    })
                  }
                >
                  <option value="">{t.cuentas.sinDefinir}</option>
                  {otras
                    .filter((otra) => otra.moneda === moneda)
                    .map(({ clave, nombre }) => (
                      <option key={clave} value={clave}>
                        {nombre}
                      </option>
                    ))}
                </select>
              </label>
            ))}
            {errorDe('pagos_desde')}
          </fieldset>
        </>
      )}

      <label className={estilos.campo}>
        {t.cuentas.identificadores}
        <textarea
          rows={3}
          value={identificadores}
          onChange={({ target }) => setIdentificadores(target.value)}
          autoComplete="off"
          spellCheck={false}
          aria-describedby="ayuda-identificadores error-identificadores"
        />
        <small id="ayuda-identificadores">{t.cuentas.ayudaIdentificadores}</small>
        {errorDe('identificadores')}
      </label>

      <ReglasTransferencia reglas={transferencias} otras={otras} onCambio={setTransferencias}>
        {errorDe('transferencias')}
      </ReglasTransferencia>

      {error !== null && errorGeneral && (
        <p className="error" role="alert">
          {textoError(t, error)}
        </p>
      )}
      {'clave' in cuenta && <small>{t.cuentas.noRehace}</small>}
      <div className={estilos.linea}>
        <button type="submit" className="principal" disabled={guardar.isPending}>
          {'clave' in cuenta ? t.cuentas.guardar : t.cuentas.agregar}
        </button>
        <button type="button" onClick={onCancelar} disabled={guardar.isPending}>
          {t.cuentas.cancelar}
        </button>
      </div>
    </form>
  )
}

function ErrorCampo({ id, children }: { id: string; children: ReactNode }) {
  if (!children) return null
  return (
    <small id={id} className="error" role="alert">
      {children}
    </small>
  )
}
