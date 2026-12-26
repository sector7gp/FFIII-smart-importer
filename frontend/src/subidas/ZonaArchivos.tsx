import { useState, type ChangeEvent, type DragEvent } from 'react'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { useSubirArchivos } from './subidas'
import estilos from './ZonaArchivos.module.css'

export function ZonaArchivos() {
  const t = useTextos()
  const subir = useSubirArchivos()
  const [arrastrando, setArrastrando] = useState(false)

  function enviar(archivos: File[]) {
    if (archivos.length > 0 && !subir.isPending) subir.mutate(archivos)
  }

  function elegir(evento: ChangeEvent<HTMLInputElement>) {
    enviar(Array.from(evento.target.files ?? []))
    // Permite volver a elegir el mismo archivo.
    evento.target.value = ''
  }

  function soltar(evento: DragEvent) {
    evento.preventDefault()
    setArrastrando(false)
    enviar(Array.from(evento.dataTransfer.files))
  }

  return (
    <>
      <label
        className={estilos.zona}
        data-arrastrando={arrastrando}
        onDragOver={(evento) => {
          evento.preventDefault()
          setArrastrando(true)
        }}
        onDragLeave={() => setArrastrando(false)}
        onDrop={soltar}
      >
        <input
          type="file"
          multiple
          accept=".pdf,.xlsx,.csv"
          onChange={elegir}
          disabled={subir.isPending}
        />
        <span>{t.subir.zona}</span>
        <small>{t.subir.limites}</small>
      </label>
      {subir.isPending && <p role="status">{t.subir.subiendo}</p>}
      {subir.isError && (
        <p className="error" role="alert">
          {textoError(t, subir.error)}
        </p>
      )}
    </>
  )
}
