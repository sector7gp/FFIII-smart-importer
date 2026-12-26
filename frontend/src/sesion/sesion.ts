import {
  MutationCache,
  QueryCache,
  QueryClient,
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { api, ErrorApi, esSinSesion, resolver } from '../api/cliente'

const sesionQuery = queryOptions({
  queryKey: ['me'],
  // `null` = sin sesión.
  queryFn: async (): Promise<string | null> => {
    try {
      return (await resolver(api.GET('/api/me'))).usuario
    } catch (error) {
      if (esSinSesion(error)) return null
      throw error
    }
  },
})

/** Borra de memoria todo menos la sesión, para que un usuario no vea datos del anterior. */
function olvidarDatos(queryClient: QueryClient) {
  queryClient.removeQueries({ predicate: ({ queryKey }) => queryKey[0] !== 'me' })
}

/** Pasa a "sin sesión": la app muestra el login. */
async function cerrar(queryClient: QueryClient) {
  await queryClient.cancelQueries()
  queryClient.setQueryData(sesionQuery.queryKey, null)
  olvidarDatos(queryClient)
}

export function crearQueryClient(): QueryClient {
  // La sesión vence: cualquier llamada puede responder que ya no la hay.
  const onError = (error: Error) => {
    if (esSinSesion(error)) void cerrar(queryClient)
  }
  const queryClient: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    // Los errores se muestran enseguida, con la opción de reintentar.
    defaultOptions: { queries: { retry: false } },
  })
  return queryClient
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
      if (usuario === null) throw new ErrorApi('No se pudo iniciar la sesión.')
    },
    // No conservar la contraseña en la caché de mutaciones.
    gcTime: 0,
  })
}

export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => resolver(api.POST('/api/auth/logout')),
    onSuccess: () => cerrar(queryClient),
  })
}
