import { Navigate, Route, Routes } from 'react-router'
import { Layout } from './componentes/Layout'
import { EnConstruccion } from './paginas/EnConstruccion'
import { Login } from './paginas/Login'
import { NoEncontrada } from './paginas/NoEncontrada'
import { Revisar } from './paginas/Revisar'
import { Subir } from './paginas/Subir'
import { useSesion } from './sesion/sesion'

export function App() {
  const sesion = useSesion()

  if (sesion.data === undefined) {
    return (
      <main className="aviso">
        {sesion.isError ? (
          <>
            <p className="error" role="alert">
              {sesion.error.message}
            </p>
            <button type="button" onClick={() => sesion.refetch()}>
              Reintentar
            </button>
          </>
        ) : (
          <p role="status">Cargando…</p>
        )}
      </main>
    )
  }

  if (sesion.data === null) {
    return (
      <Routes>
        <Route path="login" element={<Login />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    )
  }

  return (
    <Routes>
      <Route element={<Layout usuario={sesion.data} />}>
        <Route index element={<Navigate to="/subir" replace />} />
        <Route path="login" element={<Navigate to="/subir" replace />} />
        <Route path="subir" element={<Subir />} />
        <Route path="revisar/:id" element={<Revisar />} />
        <Route path="historial" element={<EnConstruccion titulo="Historial" />} />
        <Route path="*" element={<NoEncontrada />} />
      </Route>
    </Routes>
  )
}
