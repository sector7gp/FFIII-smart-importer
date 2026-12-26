import { useState } from 'react'
import { Navigate, Route, Routes, useNavigate } from 'react-router'
import { AvisoError } from './componentes/AvisoError'
import { Layout } from './componentes/Layout'
import { textoError } from './i18n/errores'
import { useTextos } from './i18n/idioma'
import { Historial } from './paginas/Historial'
import { Login } from './paginas/Login'
import { NoEncontrada } from './paginas/NoEncontrada'
import { Revisar } from './paginas/Revisar'
import { Subir } from './paginas/Subir'
import { useSesion } from './sesion/sesion'

export function App() {
  const t = useTextos()
  const navegar = useNavigate()
  const sesion = useSesion()
  // Quién usa esta pestaña. Se olvida al ingresar desde acá, no al cerrarse la sesión.
  const [usuario, setUsuario] = useState<string | null>(null)
  if (usuario === null && sesion.data) setUsuario(sesion.data)

  if (sesion.data === undefined) {
    return (
      <main className="aviso">
        {sesion.isError ? (
          <AvisoError
            mensaje={textoError(t, sesion.error)}
            onReintentar={() => sesion.refetch()}
          />
        ) : (
          <p role="status">{t.comun.cargando}</p>
        )}
      </main>
    )
  }

  if (sesion.data === null) {
    return (
      <Routes>
        <Route path="login" element={<Login onIngresar={() => setUsuario(null)} />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    )
  }

  const actual = sesion.data

  // Entró el otro usuario desde otra pestaña: lo que se suba desde acá sería suyo.
  if (usuario !== null && usuario !== actual) {
    return (
      <main className="aviso">
        <p role="alert">{t.otroUsuario.aviso(actual)}</p>
        <button
          type="button"
          className="principal"
          onClick={() => {
            void navegar('/subir')
            setUsuario(actual)
          }}
        >
          {t.otroUsuario.seguir(actual)}
        </button>
      </main>
    )
  }

  return (
    <Routes>
      <Route element={<Layout usuario={actual} />}>
        <Route index element={<Navigate to="/subir" replace />} />
        <Route path="login" element={<Navigate to="/subir" replace />} />
        <Route path="subir" element={<Subir />} />
        <Route path="revisar/:id" element={<Revisar />} />
        <Route path="historial" element={<Historial />} />
        <Route path="*" element={<NoEncontrada />} />
      </Route>
    </Routes>
  )
}
