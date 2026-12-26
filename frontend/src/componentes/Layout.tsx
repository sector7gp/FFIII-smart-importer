import { NavLink, Outlet } from 'react-router'
import estilos from './Layout.module.css'

interface Props {
  usuario: string | null
  onSalir: () => void
}

export function Layout({ usuario, onSalir }: Props) {
  return (
    <>
      <header className={estilos.header}>
        <span className={estilos.marca}>ff3-importer</span>
        {usuario !== null && (
          <>
            <nav className={estilos.nav} aria-label="Principal">
              <NavLink to="/subir">Subir</NavLink>
              <NavLink to="/historial">Historial</NavLink>
            </nav>
            <div className={estilos.sesion}>
              <span>{usuario}</span>
              <button type="button" onClick={onSalir}>
                Salir
              </button>
            </div>
          </>
        )}
      </header>
      <main className={estilos.contenido}>
        {usuario !== null ? <Outlet /> : <p role="status">Cerraste la sesión.</p>}
      </main>
    </>
  )
}
