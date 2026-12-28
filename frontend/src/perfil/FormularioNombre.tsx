import { useState, type FormEvent } from 'react'
import type { Yo } from '../api/esquema'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import estilos from './Perfil.module.css'
import { useCambiarNombre } from './perfil'

export function FormularioNombre({ yo }: { yo: Yo }) {
  const t = useTextos()
  // `null`: sin editar, se ve el actual aunque cambie, por ejemplo al cargar otro token.
  const [borrador, setBorrador] = useState<string | null>(null)
  const nombre = borrador ?? yo.nombre
  const cambiar = useCambiarNombre(() => setBorrador(null))

  function enviar(evento: FormEvent) {
    evento.preventDefault()
    cambiar.mutate(nombre.trim())
  }

  return (
    <form className={estilos.formulario} onSubmit={enviar}>
      <label>
        {t.perfil.nombre}
        <input
          value={nombre}
          onChange={({ target }) => setBorrador(target.value)}
          autoComplete="nickname"
          maxLength={40}
          aria-describedby="ayuda-nombre"
          required
        />
        <small id="ayuda-nombre">{t.perfil.ayudaNombre}</small>
      </label>
      {cambiar.isError && (
        <p className="error" role="alert">
          {textoError(t, cambiar.error)}
        </p>
      )}
      {cambiar.isSuccess && <p role="status">{t.perfil.nombreGuardado}</p>}
      <div className={estilos.acciones}>
        <button type="submit" className="principal" disabled={cambiar.isPending}>
          {t.perfil.guardarNombre}
        </button>
        {yo.nombre_personalizado && (
          <button type="button" onClick={() => cambiar.mutate(null)} disabled={cambiar.isPending}>
            {t.perfil.nombrePorDefecto}
          </button>
        )}
      </div>
    </form>
  )
}
