import { useTextos } from '../i18n/idioma'

interface Props {
  mensaje: string
  onReintentar: () => void
}

export function AvisoError({ mensaje, onReintentar }: Props) {
  const t = useTextos()
  return (
    <p className="error" role="alert">
      {mensaje}{' '}
      <button type="button" onClick={onReintentar}>
        {t.comun.reintentar}
      </button>
    </p>
  )
}
