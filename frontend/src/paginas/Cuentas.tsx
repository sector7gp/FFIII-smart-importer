import { useState } from 'react'
import type { Configuracion, CuentaConfigurada, CuentaDisponible } from '../api/esquema'
import { AvisoError } from '../componentes/AvisoError'
import { useConfiguracion } from '../cuentas/cuentas'
import estilos from '../cuentas/Cuentas.module.css'
import { FilaCuenta } from '../cuentas/FilaCuenta'
import { FormularioCuenta } from '../cuentas/FormularioCuenta'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'

type Aviso = 'agregada' | 'guardada' | 'quitada'

export function Cuentas() {
  const t = useTextos()
  const configuracion = useConfiguracion()
  const [abierta, setAbierta] = useState<CuentaConfigurada | CuentaDisponible | null>(null)
  const [aviso, setAviso] = useState<Aviso | null>(null)

  function abrir(cuenta: CuentaConfigurada | CuentaDisponible) {
    setAviso(null)
    setAbierta(cuenta)
  }

  return (
    <>
      <h1>{t.cuentas.titulo}</h1>
      {aviso !== null && <p role="status">{t.cuentas.avisos[aviso]}</p>}
      {configuracion.isPending && <p role="status">{t.comun.cargando}</p>}
      {configuracion.isError && (
        <AvisoError
          mensaje={textoError(t, configuracion.error)}
          onReintentar={() => configuracion.refetch()}
        />
      )}
      {configuracion.data !== undefined &&
        (abierta === null ? (
          <Lista configuracion={configuracion.data} onAbrir={abrir} onAviso={setAviso} />
        ) : (
          <FormularioCuenta
            cuenta={abierta}
            configuracion={configuracion.data}
            onGuardada={() => {
              setAviso('clave' in abierta ? 'guardada' : 'agregada')
              setAbierta(null)
            }}
            onCancelar={() => setAbierta(null)}
          />
        ))}
    </>
  )
}

interface PropsLista {
  configuracion: Configuracion
  onAbrir: (cuenta: CuentaConfigurada | CuentaDisponible) => void
  onAviso: (aviso: Aviso | null) => void
}

function Lista({ configuracion, onAbrir, onAviso }: PropsLista) {
  const t = useTextos()
  const { configuradas, disponibles, formatos } = configuracion
  const [elegida, setElegida] = useState('')
  const nueva = disponibles.find(({ ff3_id }) => ff3_id === elegida)

  return (
    <>
      {configuradas.length === 0 ? (
        <p>{t.cuentas.vacio}</p>
      ) : (
        <div className="tabla">
          <table>
            <thead>
              <tr>
                <th scope="col">{t.columnas.cuenta}</th>
                <th scope="col">{t.cuentas.moneda}</th>
                <th scope="col">{t.cuentas.formatos}</th>
                <th scope="col">{t.columnas.acciones}</th>
              </tr>
            </thead>
            <tbody>
              {configuradas.map((cuenta) => (
                <FilaCuenta
                  key={cuenta.clave}
                  cuenta={cuenta}
                  formatos={formatos}
                  onEditar={() => onAbrir(cuenta)}
                  onCambio={onAviso}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
      <form
        className={estilos.agregar}
        onSubmit={(evento) => {
          evento.preventDefault()
          if (nueva) onAbrir(nueva)
        }}
      >
        <label htmlFor="disponibles">{t.cuentas.deFirefly}</label>
        {disponibles.length === 0 ? (
          <p>{t.cuentas.sinDisponibles}</p>
        ) : (
          <div className={estilos.linea}>
            <select
              id="disponibles"
              value={nueva ? elegida : ''}
              onChange={({ target }) => setElegida(target.value)}
              required
            >
              <option value="" disabled>
                {t.comun.elegirCuenta}
              </option>
              {disponibles.map(({ ff3_id, nombre, moneda }) => (
                <option key={ff3_id} value={ff3_id}>
                  {nombre} ({moneda})
                </option>
              ))}
            </select>
            <button type="submit">{t.cuentas.configurar}</button>
          </div>
        )}
      </form>
    </>
  )
}
