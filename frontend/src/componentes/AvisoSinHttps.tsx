import { useTextos } from '../i18n/idioma'
import { viajaSinCifrar } from './https'

/** Para las pantallas donde se escribe o se muestra una contraseña o un token. */
export function AvisoSinHttps() {
  const t = useTextos()
  if (!viajaSinCifrar(window.location)) return null
  return (
    <p className="error" role="note">
      {t.comun.sinHttps}
    </p>
  )
}
