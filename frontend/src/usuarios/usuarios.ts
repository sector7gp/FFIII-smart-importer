import { queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, resolver } from '../api/cliente'
import type { ConPasswordProvisoria, Usuario } from '../api/esquema'

const usuariosQuery = queryOptions({
  queryKey: ['usuarios'],
  // TODO contrato: `nombre` es de la v0.6.
  queryFn: async () => (await resolver(api.GET('/api/usuarios'))).usuarios as Usuario[],
})

export const useUsuarios = () => useQuery(usuariosQuery)

function useCambioUsuarios<Datos>(mutationFn: (datos: Datos) => Promise<void>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    // También si falla: puede que la lista esté vieja. No se espera, para no trabar el formulario.
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: usuariosQuery.queryKey })
    },
  })
}

// La contraseña provisoria va directo a `onProvisoria`: no pasa por la caché de mutaciones.

export function useCrearUsuario(onProvisoria: (nueva: ConPasswordProvisoria) => void) {
  return useCambioUsuarios(async (usuario: string) =>
    onProvisoria(await resolver(api.POST('/api/usuarios', { body: { usuario } }))),
  )
}

export function useResetearPassword(
  usuario: string,
  onProvisoria: (nueva: ConPasswordProvisoria) => void,
) {
  return useCambioUsuarios<void>(async () =>
    onProvisoria(
      await resolver(
        api.POST('/api/usuarios/{usuario}/password', { params: { path: { usuario } } }),
      ),
    ),
  )
}

export function useActivar(usuario: string) {
  const queryClient = useQueryClient()
  return useCambioUsuarios(async (activo: boolean) => {
    const cambiado = (await resolver(
      api.PATCH('/api/usuarios/{usuario}', { params: { path: { usuario } }, body: { activo } }),
    )) as Usuario
    queryClient.setQueryData(usuariosQuery.queryKey, (usuarios) =>
      usuarios?.map((otro) => (otro.usuario === usuario ? cambiado : otro)),
    )
  })
}
