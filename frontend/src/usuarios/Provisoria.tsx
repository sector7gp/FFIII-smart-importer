import { useRef, useState } from 'react'
import type { ConPasswordProvisoria } from '../api/esquema'
import { useTextos } from '../i18n/idioma'
import estilos from './Usuarios.module.css'

interface Props {
  provisoria: ConPasswordProvisoria
  onListo: () => void
}

export function Provisoria({ provisoria: { usuario, password_provisoria }, onListo }: Props) {
  const t = useTextos()
  const campo = useRef<HTMLInputElement>(null)
  const [copia, setCopia] = useState<'copiada' | 'copiarAMano' | null>(null)
  const titulo = t.usuarios.provisoriaDe(usuario.usuario)

  async function copiar() {
    try {
      // Sin HTTPS, el navegador no ofrece el portapapeles.
      await navigator.clipboard.writeText(password_provisoria)
      setCopia('copiada')
    } catch {
      campo.current?.select()
      setCopia('copiarAMano')
    }
  }

  return (
    <section className={estilos.provisoria} aria-label={titulo}>
      <h2>{titulo}</h2>
      <p role="status">{t.usuarios.provisoriaAviso}</p>
      <div className={estilos.linea}>
        <input
          ref={campo}
          value={password_provisoria}
          aria-label={titulo}
          autoComplete="off"
          spellCheck={false}
          readOnly
        />
        <button type="button" className="principal" onClick={copiar}>
          {t.usuarios.copiar}
        </button>
        <button type="button" onClick={onListo}>
          {t.usuarios.listo}
        </button>
      </div>
      {copia !== null && <p role="status">{t.usuarios[copia]}</p>}
    </section>
  )
}
