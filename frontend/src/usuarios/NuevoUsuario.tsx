import { useRef, type FormEvent } from 'react'
import type { ConPasswordProvisoria } from '../api/esquema'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { useCrearUsuario } from './usuarios'
import estilos from './Usuarios.module.css'

export function NuevoUsuario({
  onProvisoria,
}: {
  onProvisoria: (nueva: ConPasswordProvisoria) => void
}) {
  const t = useTextos()
  const campo = useRef<HTMLInputElement>(null)
  const crear = useCrearUsuario((nueva) => {
    if (campo.current) campo.current.value = ''
    onProvisoria(nueva)
  })

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (campo.current) crear.mutate(campo.current.value.trim())
  }

  return (
    <form className={estilos.nuevo} onSubmit={enviar}>
      <label htmlFor="nuevo">{t.usuarios.nuevo}</label>
      <div className={estilos.linea}>
        <input
          ref={campo}
          id="nuevo"
          autoComplete="off"
          autoCapitalize="none"
          spellCheck={false}
          aria-describedby="requisitos-usuario"
          required
        />
        <button type="submit" className="principal" disabled={crear.isPending}>
          {t.usuarios.crear}
        </button>
      </div>
      <small id="requisitos-usuario">{t.usuarios.requisitos}</small>
      {crear.isError && (
        <p className="error" role="alert">
          {textoError(t, crear.error)}
        </p>
      )}
    </form>
  )
}
