import { NavLink, Outlet } from 'react-router'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { useLogout } from '../sesion/sesion'
import estilos from './Layout.module.css'
import { SelectorIdioma } from './SelectorIdioma'

export function Layout({ usuario }: { usuario: string }) {
  const t = useTextos()
  const logout = useLogout()

  return (
    <>
      <header className={estilos.header}>
        <span className={estilos.marca}>FF3-SmartImporter</span>
        <nav className={estilos.nav} aria-label={t.menu.principal}>
          <NavLink to="/subir">{t.menu.subir}</NavLink>
          <NavLink to="/historial">{t.menu.historial}</NavLink>
        </nav>
        <div className={estilos.sesion}>
          {logout.isError && (
            <span className="error" role="alert">
              {t.menu.errorSalir(textoError(t, logout.error))}
            </span>
          )}
          <SelectorIdioma />
          <span>{usuario}</span>
          <button type="button" onClick={() => logout.mutate()} disabled={logout.isPending}>
            {t.menu.salir}
          </button>
        </div>
      </header>
      <main className={estilos.contenido}>
        <Outlet />
      </main>
    </>
  )
}
