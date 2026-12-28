/**
 * Las reglas de transferencias son expresiones regulares. La pantalla ofrece solo "empieza con":
 * `^` más el texto, con los caracteres especiales escapados.
 */
const ESPECIALES = /[\\^$.*+?()[\]{}|]/g
const SOLO_TEXTO = /^(?:[^\\^$.*+?()[\]{}|]|\\[^a-zA-Z0-9_])+$/

export function empiezaCon(texto: string): string {
  return '^' + texto.replace(ESPECIALES, '\\$&')
}

/** El texto de una regla "empieza con", o `null` si la expresión dice otra cosa. */
export function textoDeRegla(match: string): string | null {
  const cuerpo = match.slice(1)
  if (!match.startsWith('^') || !SOLO_TEXTO.test(cuerpo)) return null
  return cuerpo.replace(/\\(.)/g, '$1')
}
