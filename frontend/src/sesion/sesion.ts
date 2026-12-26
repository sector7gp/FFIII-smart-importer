import {
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from '@tanstack/react-query'
import { api, ErrorApi, resolver } from '../api/cliente'

const sesionQuery = queryOptions({
  queryKey: ['me'],
  // `null` = sin sesión.
  queryFn: async (): Promise<string | null> => {
    try {
      return (await resolver(api.GET('/api/me'))).usuario
    } catch (error) {
      if (error instanceof ErrorApi && error.status === 401) return null
      throw error
    }
  },
  retry: false,
})

/** Borra de memoria todo menos la sesión, para que un usuario no vea datos del anterior. */
function olvidarDatos(queryClient: QueryClient) {
  queryClient.removeQueries({ predicate: ({ queryKey }) => queryKey[0] !== 'me' })
}

export function useSesion() {
  return useQuery(sesionQuery)
}

export function useLogin() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (credenciales: { usuario: string; password: string }) => {
      await resolver(api.POST('/api/auth/login', { body: credenciales }))
      olvidarDatos(queryClient)
      const usuario = await queryClient.fetchQuery(sesionQuery)
      if (usuario === null) throw new ErrorApi('No se pudo iniciar la sesión.', null)
    },
    // No conservar la contraseña en la caché de mutaciones.
    gcTime: 0,
  })
}

export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => resolver(api.POST('/api/auth/logout')),
    onSuccess: async () => {
      await queryClient.cancelQueries()
      queryClient.setQueryData(sesionQuery.queryKey, null)
      olvidarDatos(queryClient)
    },
  })
}
