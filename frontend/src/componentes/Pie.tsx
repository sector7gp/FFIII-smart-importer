import estilos from './Pie.module.css'

export function Pie() {
  return (
    <footer className={estilos.pie}>
      ©&nbsp;2026{' '}
      <a href="https://tantech.cc" target="_blank" rel="noreferrer">
        TanTech.cc
      </a>
    </footer>
  )
}
