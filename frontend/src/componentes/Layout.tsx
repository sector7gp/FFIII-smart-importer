import { NavLink, Outlet } from 'react-router'
import { useLogout } from '../sesion/sesion'
import estilos from './Layout.module.css'

export function Layout({ usuario }: { usuario: string }) {
  const logout = useLogout()

  return (
    <>
      <header className={estilos.header}>
        <span className={estilos.marca}>ff3-importer</span>
        <nav className={estilos.nav} aria-label="Principal">
          <NavLink to="/subir">Subir</NavLink>
          <NavLink to="/historial">Historial</NavLink>
        </nav>
        <div className={estilos.sesion}>
          {logout.isError && (
            <span className="error" role="alert">
              No se pudo cerrar la sesión: {logout.error.message}
            </span>
          )}
          <span>{usuario}</span>
          <button type="button" onClick={() => logout.mutate()} disabled={logout.isPending}>
            Salir
          </button>
        </div>
      </header>
      <main className={estilos.contenido}>
        <Outlet />
      </main>
    </>
  )
}
