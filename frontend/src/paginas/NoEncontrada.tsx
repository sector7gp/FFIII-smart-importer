import { Link } from 'react-router'
import { useTextos } from '../i18n/idioma'

export function NoEncontrada() {
  const t = useTextos()
  return (
    <>
      <h1>{t.noEncontrada.titulo}</h1>
      <Link to="/subir">{t.noEncontrada.volver}</Link>
    </>
  )
}
