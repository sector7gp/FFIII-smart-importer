import type { ConPasswordProvisoria, Usuario } from '../api/esquema'
import { formatearMomento } from '../formato/formato'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { useActivar, useResetearPassword } from './usuarios'
import estilos from './Usuarios.module.css'

interface Props {
  usuario: Usuario
  onProvisoria: (nueva: ConPasswordProvisoria) => void
}

export function FilaUsuario({ usuario: datos, onProvisoria }: Props) {
  const t = useTextos()
  const { usuario, activo } = datos
  const activar = useActivar(usuario)
  const resetear = useResetearPassword(usuario, onProvisoria)
  const ocupado = activar.isPending || resetear.isPending
  const error = activar.error ?? resetear.error

  function cambiarAcceso() {
    if (activo && !window.confirm(t.usuarios.confirmarDesactivar(usuario))) return
    resetear.reset()
    activar.mutate(!activo)
  }

  function confirmarReseteo() {
    if (!window.confirm(t.usuarios.confirmarResetear(usuario))) return
    activar.reset()
    resetear.mutate()
  }

  const acceso = activo ? t.usuarios.desactivar : t.usuarios.activar
  return (
    <tr className={activo ? undefined : 'atenuada'}>
      <th scope="row">
        {usuario}
        {datos.admin && (
          <>
            {' '}
            <span className={estilos.insignia}>{t.usuarios.administrador}</span>
          </>
        )}
        {/* Con "Nombre:" adelante: la persona puede elegir "Administrador" como nombre. */}
        {datos.nombre && <small>{t.usuarios.nombre(datos.nombre)}</small>}
      </th>
      <td>
        {activo ? t.usuarios.activo : t.usuarios.desactivado}
        {datos.debe_cambiar_password && <small>{t.usuarios.sinEntrar}</small>}
        {!datos.tiene_token && <small>{t.usuarios.sinToken}</small>}
      </td>
      <td>{datos.creado === null ? '—' : formatearMomento(datos.creado)}</td>
      <td>
        {datos.gestion === 'servidor' ? (
          t.usuarios.enServidor
        ) : (
          <div className={estilos.linea}>
            <button
              type="button"
              aria-label={t.usuarios.accionDe(acceso, usuario)}
              onClick={cambiarAcceso}
              disabled={ocupado}
            >
              {acceso}
            </button>
            <button
              type="button"
              aria-label={t.usuarios.accionDe(t.usuarios.resetear, usuario)}
              onClick={confirmarReseteo}
              disabled={ocupado}
            >
              {t.usuarios.resetear}
            </button>
          </div>
        )}
        {error && (
          <small className="error" role="alert">
            {textoError(t, error)}
          </small>
        )}
      </td>
    </tr>
  )
}
