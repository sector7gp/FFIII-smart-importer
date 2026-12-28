import type { FormEvent } from 'react'
import { AvisoSinHttps } from '../componentes/AvisoSinHttps'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import estilos from './Perfil.module.css'
import { useGuardarToken } from './perfil'

/** Un token recién guardado, hasta que la persona confirma que el usuario de Firefly es el suyo. */
export interface TokenPorConfirmar {
  email: string
  esAjeno: boolean
}

interface Props {
  porConfirmar: TokenPorConfirmar | null
  onCambio: (porConfirmar: TokenPorConfirmar | null) => void
}

export function TokenFirefly({ porConfirmar, onCambio }: Props) {
  const t = useTextos()

  if (porConfirmar !== null && !porConfirmar.esAjeno) {
    return (
      <div className={estilos.formulario} role="group" aria-labelledby="confirmar-token">
        <p id="confirmar-token" role="status">
          {t.perfil.tokenDe} <strong>{porConfirmar.email}</strong>. {t.perfil.esTuyo}
        </p>
        <div className={estilos.acciones}>
          <button type="button" className="principal" onClick={() => onCambio(null)}>
            {t.perfil.esMio}
          </button>
          <button type="button" onClick={() => onCambio({ ...porConfirmar, esAjeno: true })}>
            {t.perfil.noEsMio}
          </button>
        </div>
      </div>
    )
  }

  return (
    <>
      {porConfirmar !== null && (
        <p className="error" role="alert">
          {t.perfil.reemplazarToken(porConfirmar.email)}
        </p>
      )}
      <FormularioToken onGuardado={(email) => onCambio({ email, esAjeno: false })} />
    </>
  )
}

function FormularioToken({ onGuardado }: { onGuardado: (email: string) => void }) {
  const t = useTextos()
  const guardar = useGuardarToken(onGuardado)

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    guardar.mutate(String(new FormData(evento.currentTarget).get('token')).trim())
  }

  return (
    <form className={estilos.formulario} onSubmit={enviar}>
      <AvisoSinHttps />
      <p>
        {t.perfil.dondeToken}{' '}
        <em lang="en">
          Options → Profile → OAuth → Personal Access Tokens → Create new token
        </em>
        . {t.perfil.cuidarToken}
      </p>
      <label>
        {t.perfil.token}
        {/* No es type="password": el navegador ofrecería guardarlo. */}
        <input
          name="token"
          className={estilos.oculto}
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          required
        />
      </label>
      {guardar.isError && (
        <p className="error" role="alert">
          {textoError(t, guardar.error)}
        </p>
      )}
      <button type="submit" className="principal" disabled={guardar.isPending}>
        {guardar.isPending ? t.perfil.probandoToken : t.perfil.guardarToken}
      </button>
    </form>
  )
}
