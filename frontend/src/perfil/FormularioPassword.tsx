import { useState, type FormEvent } from 'react'
import { AvisoSinHttps } from '../componentes/AvisoSinHttps'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import estilos from './Perfil.module.css'
import { problemaPassword, useCambiarPassword, type ProblemaPassword } from './perfil'

export function FormularioPassword({ usuario }: { usuario: string }) {
  const t = useTextos()
  const cambiar = useCambiarPassword()
  const [problema, setProblema] = useState<ProblemaPassword | null>(null)

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    const formulario = evento.currentTarget
    const datos = new FormData(formulario)
    const [actual, nueva, repetida] = ['actual', 'nueva', 'repetida'].map((campo) =>
      String(datos.get(campo)),
    ) as [string, string, string]
    const encontrado = problemaPassword(actual, nueva, repetida)
    setProblema(encontrado)
    cambiar.reset()
    if (encontrado === null) {
      cambiar.mutate({ actual, nueva }, { onSuccess: () => formulario.reset() })
    }
  }

  return (
    <form className={estilos.formulario} onSubmit={enviar}>
      <AvisoSinHttps />
      {/* Para que el gestor de contraseñas sepa de quién es. */}
      <input type="text" autoComplete="username" value={usuario} readOnly hidden />
      <label>
        {t.perfil.actual}
        <input name="actual" type="password" autoComplete="current-password" required />
      </label>
      <label>
        {t.perfil.nueva}
        <input
          name="nueva"
          type="password"
          autoComplete="new-password"
          aria-describedby="requisitos"
          required
        />
        <small id="requisitos">{t.perfil.requisitos}</small>
      </label>
      <label>
        {t.perfil.repetida}
        <input name="repetida" type="password" autoComplete="new-password" required />
      </label>
      {(problema !== null || cambiar.isError) && (
        <p className="error" role="alert">
          {problema !== null
            ? t.perfil.problemas[problema]
            : cambiar.isError && textoError(t, cambiar.error)}
        </p>
      )}
      {cambiar.isSuccess && <p role="status">{t.perfil.passwordCambiada}</p>}
      <button type="submit" className="principal" disabled={cambiar.isPending}>
        {t.perfil.cambiarPassword}
      </button>
    </form>
  )
}
