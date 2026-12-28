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

  function mover(indice: number, pasos: 1 | -1) {
    const nuevas = [...filas]
    const [fila] = nuevas.splice(indice, 1)
    nuevas.splice(indice + pasos, 0, fila!)
    guardar(nuevas)
  }

  function quitar({ id, regla, texto }: Fila) {
    // Una escrita a mano no se puede volver a crear desde acá.
    if (texto === null && !window.confirm(t.cuentas.confirmarQuitarRegla(regla.match))) return
    guardar(filas.filter((fila) => fila.id !== id))
  }

  /** Subir, bajar y quitar. Con una sola regla no hay nada que ordenar. */
  function acciones(fila: Fila, indice: number) {
    const nombre = fila.texto ?? fila.regla.match
    return (
      <div className={estilos.linea}>
        {filas.length > 1 && (
          <>
            <button
              type="button"
              aria-label={t.cuentas.subirRegla(nombre)}
              title={t.cuentas.subir}
              onClick={() => mover(indice, -1)}
              disabled={indice === 0}
            >
              ↑
            </button>
            <button
              type="button"
              aria-label={t.cuentas.bajarRegla(nombre)}
              title={t.cuentas.bajar}
              onClick={() => mover(indice, 1)}
              disabled={indice === filas.length - 1}
            >
              ↓
            </button>
          </>
        )}
        <button
          type="button"
          aria-label={t.cuentas.quitarRegla(nombre)}
          onClick={() => quitar(fila)}
        >
          {t.cuentas.quitar}
        </button>
      </div>
    )
  }

  return (
    <fieldset aria-describedby="ayuda-reglas error-transferencias">
      <legend>{t.cuentas.transferencias}</legend>
      <small id="ayuda-reglas">{t.cuentas.ayudaTransferencias}</small>
      {filas.map((fila, indice) => {
        const { id, regla, texto } = fila
        return texto === null ? (
          <div key={id} className={estilos.reglaFija}>
            <div>
              <code>{regla.match}</code> →{' '}
              {otras.find(({ clave }) => clave === regla.cuenta)?.nombre ?? regla.cuenta}
              <small className={estilos.ayuda}>{t.cuentas.reglaFija}</small>
            </div>
            {acciones(fila, indice)}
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
            {acciones(fila, indice)}
          </div>
        )
      })}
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
