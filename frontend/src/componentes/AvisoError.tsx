interface Props {
  mensaje: string
  onReintentar: () => void
}

export function AvisoError({ mensaje, onReintentar }: Props) {
  return (
    <p className="error" role="alert">
      {mensaje}{' '}
      <button type="button" onClick={onReintentar}>
        Reintentar
      </button>
    </p>
  )
}
