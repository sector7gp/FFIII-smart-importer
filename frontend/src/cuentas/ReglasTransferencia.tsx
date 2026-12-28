import { useState, type ReactNode } from 'react'
import type { CuentaConfigurada, DatosCuenta } from '../api/esquema'
import { useTextos } from '../i18n/idioma'
import estilos from './Cuentas.module.css'
import { empiezaCon, textoDeRegla } from './reglas'

type Regla = DatosCuenta['transferencias'][number]

interface Fila {
  id: number
  regla: Regla
  /** Lo que se escribe, o `null` si la regla no es de "empieza con" y no se toca. */
  texto: string | null
}

interface Props {
  reglas: Regla[]
  otras: CuentaConfigurada[]
  onCambio: (reglas: Regla[]) => void
  children: ReactNode
}

export function ReglasTransferencia({ reglas, otras, onCambio, children }: Props) {
  const t = useTextos()
  const [filas, setFilas] = useState<Fila[]>(() =>
    reglas.map((regla, id) => ({ id, regla, texto: textoDeRegla(regla.match) })),
  )

  function guardar(nuevas: Fila[]) {
    setFilas(nuevas)
    onCambio(nuevas.map(({ regla }) => regla))
  }
  const cambiar = (id: number, cambio: (fila: Fila) => Fila) =>
    guardar(filas.map((fila) => (fila.id === id ? cambio(fila) : fila)))

  return (
    <fieldset aria-describedby="ayuda-reglas error-transferencias">
      <legend>{t.cuentas.transferencias}</legend>
      <small id="ayuda-reglas">{t.cuentas.ayudaTransferencias}</small>
      {filas.map(({ id, regla, texto }) =>
        texto === null ? (
          <div key={id}>
            <code>{regla.match}</code> →{' '}
            {otras.find(({ clave }) => clave === regla.cuenta)?.nombre ?? regla.cuenta}
            <small className={estilos.ayuda}>{t.cuentas.reglaFija}</small>
          </div>
        ) : (
          <div key={id} className={estilos.regla}>
            <label className={estilos.campo}>
              {t.cuentas.empiezaCon}
              <input
                value={texto}
                onChange={({ target }) =>
                  cambiar(id, (fila) => ({
                    ...fila,
                    texto: target.value,
                    regla: { ...fila.regla, match: empiezaCon(target.value.trim()) },
                  }))
                }
                autoComplete="off"
                spellCheck={false}
                pattern=".*\S.*"
                maxLength={99}
                required
              />
            </label>
            <label className={estilos.campo}>
              {t.cuentas.otraCuenta}
              <select
                value={regla.cuenta}
                onChange={({ target }) =>
                  cambiar(id, (fila) => ({
                    ...fila,
                    regla: { ...fila.regla, cuenta: target.value },
                  }))
                }
                required
              >
                <option value="" disabled>
                  {t.comun.elegirCuenta}
                </option>
                {otras.map(({ clave, nombre }) => (
                  <option key={clave} value={clave}>
                    {nombre}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              aria-label={t.cuentas.quitarRegla(texto)}
              onClick={() => guardar(filas.filter((fila) => fila.id !== id))}
            >
              {t.cuentas.quitar}
            </button>
          </div>
        ),
      )}
      {otras.length === 0 ? (
        <small>{t.cuentas.faltaOtra}</small>
      ) : (
        <button
          type="button"
          onClick={() =>
            guardar([
              ...filas,
              {
                id: Math.max(-1, ...filas.map(({ id }) => id)) + 1,
                texto: '',
                regla: { match: '', cuenta: '' },
              },
            ])
          }
        >
          {t.cuentas.agregarRegla}
        </button>
      )}
      {children}
    </fieldset>
  )
}
