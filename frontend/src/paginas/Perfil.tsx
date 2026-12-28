import { useState } from 'react'
import type { Yo } from '../api/esquema'
import { useTextos } from '../i18n/idioma'
import { FormularioPassword } from '../perfil/FormularioPassword'
import { TokenFirefly, type TokenPorConfirmar } from '../perfil/TokenFirefly'

export function Perfil({ yo }: { yo: Yo }) {
  const t = useTextos()
  const [porConfirmar, setPorConfirmar] = useState<TokenPorConfirmar | null>(null)

  return (
    <>
      <h1>{t.perfil.titulo}</h1>
      <p>
        {t.login.usuario}: <strong>{yo.usuario}</strong>
      </p>
      {yo.gestion === 'servidor' ? (
        <p>{t.perfil.enServidor}</p>
      ) : (
        <>
          <h2>{t.perfil.password}</h2>
          <FormularioPassword usuario={yo.usuario} />
          <h2>{t.perfil.token}</h2>
          {porConfirmar === null && <p>{t.perfil.tokenCargado}</p>}
          <TokenFirefly porConfirmar={porConfirmar} onCambio={setPorConfirmar} />
        </>
      )}
    </>
  )
}
