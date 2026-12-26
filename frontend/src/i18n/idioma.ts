import { useSyncExternalStore } from 'react'
import { en } from './en'
import { es, type Textos } from './es'

export type Idioma = 'es' | 'en'

const DICCIONARIOS: Record<Idioma, Textos> = { es, en }
const CLAVE = 'idioma'

const oyentes = new Set<() => void>()
let actual: Idioma = leerGuardado()
document.documentElement.lang = actual

// El navegador puede tener bloqueado el almacenamiento: en ese caso la elección no se recuerda.
function leerGuardado(): Idioma {
  try {
    return localStorage.getItem(CLAVE) === 'en' ? 'en' : 'es'
  } catch {
    return 'es'
  }
}

export function cambiarIdioma(idioma: Idioma) {
  actual = idioma
  document.documentElement.lang = idioma
  try {
    localStorage.setItem(CLAVE, idioma)
  } catch {
    // Sin almacenamiento, vale hasta recargar.
  }
  oyentes.forEach((avisar) => avisar())
}

function suscribir(avisar: () => void) {
  oyentes.add(avisar)
  return () => oyentes.delete(avisar)
}

export function useIdioma(): Idioma {
  return useSyncExternalStore(suscribir, () => actual)
}

/** Los textos de la interfaz en el idioma elegido. */
export function useTextos(): Textos {
  return DICCIONARIOS[useIdioma()]
}
