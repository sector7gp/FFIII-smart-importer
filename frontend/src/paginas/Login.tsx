import type { FormEvent } from 'react'
import { SelectorIdioma } from '../componentes/SelectorIdioma'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { useLogin } from '../sesion/sesion'
import estilos from './Login.module.css'

export function Login({ onIngresar }: { onIngresar: () => void }) {
  const t = useTextos()
  const login = useLogin()

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    onIngresar()
    const datos = new FormData(evento.currentTarget)
    login.mutate({
      usuario: String(datos.get('usuario')),
      password: String(datos.get('password')),
    })
  }

  return (
    <main className={estilos.pagina}>
      <form className={estilos.formulario} onSubmit={enviar}>
        <h1>FF3-SmartImporter</h1>
        <label>
          {t.login.usuario}
          <input name="usuario" autoComplete="username" autoCapitalize="none" required autoFocus />
        </label>
        <label>
          {t.login.password}
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        {login.isError && (
          <p className="error" role="alert">
            {textoError(t, login.error)}
          </p>
        )}
        <button type="submit" disabled={login.isPending}>
          {login.isPending ? t.login.ingresando : t.login.ingresar}
        </button>
        <SelectorIdioma />
      </form>
    </main>
  )
}
