import type { FormEvent } from 'react'
import { useLogin } from '../sesion/sesion'
import estilos from './Login.module.css'

export function Login() {
  const login = useLogin()

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    const datos = new FormData(evento.currentTarget)
    login.mutate({
      usuario: String(datos.get('usuario')),
      password: String(datos.get('password')),
    })
  }

  return (
    <main className={estilos.pagina}>
      <form className={estilos.formulario} onSubmit={enviar}>
        <h1>ff3-importer</h1>
        <label>
          Usuario
          <input name="usuario" autoComplete="username" autoCapitalize="none" required autoFocus />
        </label>
        <label>
          Contraseña
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        {login.isError && (
          <p className="error" role="alert">
            {login.error.message}
          </p>
        )}
        <button type="submit" disabled={login.isPending}>
          {login.isPending ? 'Ingresando…' : 'Ingresar'}
        </button>
      </form>
    </main>
  )
}
