import { ErrorApi } from '../api/cliente'
import type { CuentaConfigurada, Formato } from '../api/esquema'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { datosDe, useGuardarCuenta, useQuitarCuenta } from './cuentas'
import estilos from './Cuentas.module.css'

interface Props {
  cuenta: CuentaConfigurada
  formatos: Formato[]
  onEditar: () => void
  onCambio: (aviso: 'guardada' | 'quitada') => void
}

export function FilaCuenta({ cuenta, formatos, onEditar, onCambio }: Props) {
  const t = useTextos()
  const quitar = useQuitarCuenta(cuenta.clave, () => onCambio('quitada'))
  const vaciar = useGuardarCuenta(cuenta, () => {
    quitar.reset()
    onCambio('guardada')
  })
  const ocupada = quitar.isPending || vaciar.isPending
  const enUso = quitar.error instanceof ErrorApi && quitar.error.codigo === 'cuenta_en_uso'
  const recibe = cuenta.formatos.length > 0

  return (
    <tr>
      <th scope="row">{cuenta.nombre}</th>
      <td>{cuenta.moneda}</td>
      <td>
        {recibe
          ? cuenta.formatos.map((formato) => (
              <div key={formato}>
                {t.nombresFormato[formato] ??
                  formatos.find((otro) => otro.formato === formato)?.nombre ??
                  formato}
              </div>
            ))
          : t.cuentas.sinFormatos}
      </td>
      <td>
        <div className={estilos.linea}>
          <button
            type="button"
            aria-label={t.cuentas.accionDe(t.cuentas.editar, cuenta.nombre)}
            onClick={onEditar}
            disabled={ocupada}
          >
            {t.cuentas.editar}
          </button>
          <button
            type="button"
            aria-label={t.cuentas.accionDe(t.cuentas.quitar, cuenta.nombre)}
            onClick={() => {
              if (window.confirm(t.cuentas.confirmarQuitar(cuenta.nombre))) quitar.mutate()
            }}
            disabled={ocupada}
          >
            {t.cuentas.quitar}
          </button>
        </div>
        {quitar.isError && (
          <small className="error" role="alert">
            {enUso ? t.cuentas.enUso : textoError(t, quitar.error)}
          </small>
        )}
        {enUso &&
          (recibe ? (
            <>
              <small>{t.cuentas.ofrecerVaciar}</small>
              <button
                type="button"
                onClick={() => vaciar.mutate({ ...datosDe(cuenta), formatos: [] })}
                disabled={ocupada}
              >
                {t.cuentas.vaciar}
              </button>
            </>
          ) : (
            <small>{t.cuentas.yaVacia}</small>
          ))}
        {vaciar.isError && (
          <small className="error" role="alert">
            {textoError(t, vaciar.error)}
          </small>
        )}
      </td>
    </tr>
  )
}
