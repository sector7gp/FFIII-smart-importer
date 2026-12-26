import { cambiarIdioma, useIdioma, useTextos, type Idioma } from '../i18n/idioma'
import estilos from './SelectorIdioma.module.css'

const IDIOMAS: [Idioma, string][] = [
  ['es', 'Español'],
  ['en', 'English'],
]

export function SelectorIdioma() {
  const t = useTextos()
  const actual = useIdioma()

  return (
    <div className={estilos.selector} role="group" aria-label={t.comun.idioma}>
      {IDIOMAS.map(([idioma, nombre]) => (
        <button
          key={idioma}
          type="button"
          lang={idioma}
          aria-label={nombre}
          title={nombre}
          aria-pressed={idioma === actual}
          onClick={() => cambiarIdioma(idioma)}
        >
          {idioma.toUpperCase()}
        </button>
      ))}
    </div>
  )
}
