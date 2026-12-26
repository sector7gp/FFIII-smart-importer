import { useState } from 'react'
import { Navigate, Route, Routes } from 'react-router'
import { Layout } from './componentes/Layout'
import { EnConstruccion } from './paginas/EnConstruccion'
import { NoEncontrada } from './paginas/NoEncontrada'

export function App() {
  // TODO contrato: usuario ficticio hasta conectar /api/me y /api/auth/logout (front/f1-login).
  const [usuario, setUsuario] = useState<string | null>('usuario1')

  return (
    <Routes>
      <Route element={<Layout usuario={usuario} onSalir={() => setUsuario(null)} />}>
        <Route index element={<Navigate to="/subir" replace />} />
        <Route path="subir" element={<EnConstruccion titulo="Subir extractos" />} />
        <Route path="historial" element={<EnConstruccion titulo="Historial" />} />
        <Route path="*" element={<NoEncontrada />} />
      </Route>
    </Routes>
  )
}
