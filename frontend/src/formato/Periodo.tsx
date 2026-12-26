import type { Subida } from '../api/esquema'
import { useTextos } from '../i18n/idioma'
import { formatearFecha } from './formato'

export function Periodo({ periodo }: { periodo: Subida['periodo'] }) {
  const t = useTextos()
  if (periodo === null) return '—'
  return t.comun.periodo(formatearFecha(periodo.desde), formatearFecha(periodo.hasta))
}
