import type { Yo } from '../api/esquema'
import { SelectorIdioma } from '../componentes/SelectorIdioma'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { FormularioPassword } from '../perfil/FormularioPassword'
import estilos from '../perfil/Perfil.module.css'
import { TokenFirefly, type TokenPorConfirmar } from '../perfil/TokenFirefly'
import { useLogout } from '../sesion/sesion'

interface Props {
  yo: Yo
  porConfirmar: TokenPorConfirmar | null
  onCambio: (porConfirmar: TokenPorConfirmar | null) => void
}

/** Lo que hay que completar antes de usar la app: primero la contraseña, después el token. */
export function PrimerIngreso({ yo, porConfirmar, onCambio }: Props) {
  const t = useTextos()
  const logout = useLogout()
  const paso = yo.debe_cambiar_password ? t.ingreso.password : t.ingreso.token

  return (
    <main className={estilos.pagina}>
      <div className={estilos.tarjeta}>
        <h1>{paso.titulo}</h1>
        <p>{paso.motivo}</p>
        {yo.debe_cambiar_password ? (
          <FormularioPassword usuario={yo.usuario} />
        ) : (
          <TokenFirefly porConfirmar={porConfirmar} onCambio={onCambio} />
        )}
        {logout.isError && (
          <p className="error" role="alert">
            {t.menu.errorSalir(textoError(t, logout.error))}
          </p>
        )}
        <div className={estilos.pie}>
          <SelectorIdioma />
          <button type="button" onClick={() => logout.mutate()} disabled={logout.isPending}>
            {t.menu.salir}
          </button>
        </div>
      </div>
    </main>
  )
}
