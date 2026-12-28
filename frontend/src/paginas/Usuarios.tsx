import { useState } from 'react'
import type { ConPasswordProvisoria } from '../api/esquema'
import { AvisoError } from '../componentes/AvisoError'
import { AvisoSinHttps } from '../componentes/AvisoSinHttps'
import { textoError } from '../i18n/errores'
import { useTextos } from '../i18n/idioma'
import { FilaUsuario } from '../usuarios/FilaUsuario'
import { NuevoUsuario } from '../usuarios/NuevoUsuario'
import { Provisoria } from '../usuarios/Provisoria'
import { useUsuarios } from '../usuarios/usuarios'

export function Usuarios() {
  const t = useTextos()
  const usuarios = useUsuarios()
  // Solo acá: al ocultarlas o salir de la pantalla, se pierden. Una por usuario, la última.
  const [provisorias, setProvisorias] = useState<ConPasswordProvisoria[]>([])

  const sin = (lista: ConPasswordProvisoria[], usuario: string) =>
    lista.filter((provisoria) => provisoria.usuario.usuario !== usuario)
  const agregar = (nueva: ConPasswordProvisoria) =>
    setProvisorias((lista) => [nueva, ...sin(lista, nueva.usuario.usuario)])

  return (
    <>
      <h1>{t.usuarios.titulo}</h1>
      <AvisoSinHttps />
      <NuevoUsuario onProvisoria={agregar} />
      {provisorias.map((provisoria) => (
        <Provisoria
          key={provisoria.usuario.usuario + provisoria.password_provisoria}
          provisoria={provisoria}
          onListo={() => setProvisorias((lista) => sin(lista, provisoria.usuario.usuario))}
        />
      ))}
      {usuarios.isPending && <p role="status">{t.comun.cargando}</p>}
      {usuarios.isError && (
        <AvisoError
          mensaje={textoError(t, usuarios.error)}
          onReintentar={() => usuarios.refetch()}
        />
      )}
      {usuarios.data !== undefined && (
        <div className="tabla">
          <table>
            <thead>
              <tr>
                <th scope="col">{t.usuarios.usuario}</th>
                <th scope="col">{t.usuarios.estado}</th>
                <th scope="col">{t.usuarios.creado}</th>
                <th scope="col">{t.columnas.acciones}</th>
              </tr>
            </thead>
            <tbody>
              {usuarios.data.map((usuario) => (
                <FilaUsuario key={usuario.usuario} usuario={usuario} onProvisoria={agregar} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
