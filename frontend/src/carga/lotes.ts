import type { Subida } from '../api/esquema'

/** Si después del último intento se deshizo algún lote (`ff3imp rollback`). */
export function seDeshizo({ estado, resultado }: Pick<Subida, 'estado' | 'resultado'>): boolean {
  if (estado !== 'listo_para_revisar' || resultado === null) return false
  return resultado.lotes.some(
    ({ revertido }) =>
      revertido !== null && Date.parse(revertido) >= Date.parse(resultado.finalizado),
  )
}
