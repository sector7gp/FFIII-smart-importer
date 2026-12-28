import {
  MutationCache,
  QueryCache,
  QueryClient,
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { useEffect } from 'react'
import { api, ErrorApi, esSinSesion, resolver } from '../api/cliente'
import type { Yo } from '../api/esquema'

const sesionQuery = queryOptions({
  queryKey: ['me'],
  // `null` = sin sesión.
  queryFn: async ({ client }): Promise<Yo | null> => {
    const yo = await leerYo()
    // La cookie es una sola por navegador: el usuario pudo cambiar desde otra pestaña.
    if (client.getQueryData<Yo | null>(['me'])?.usuario !== yo?.usuario) olvidarDatos(client)
    return yo
  },
})

async function leerYo(): Promise<Yo | null> {
  try {
    // TODO contrato: el back anterior a la v0.6 no manda el nombre.
    const yo = await resolver(api.GET('/api/me'))
    return { nombre: yo.usuario, nombre_personalizado: false, ...yo }
  } catch (error) {
    if (esSinSesion(error)) return null
    throw error
  }
}

/** Avisa a las otras pestañas que cambió la sesión. No lleva datos: cada una vuelve a preguntar. */
const CANAL = 'sesion'

function avisarOtrasPestanas() {
  const canal = new BroadcastChannel(CANAL)
  canal.postMessage(null)
  canal.close()
}

/** Borra de memoria todo menos la sesión, para que un usuario no vea datos del anterior. */
function olvidarDatos(queryClient: QueryClient) {
  queryClient.removeQueries({ predicate: ({ queryKey }) => queryKey[0] !== 'me' })
}

/** Anota lo que cambió la persona en su perfil y descarta lo leído hasta ahora. */
export function actualizarSesion(queryClient: QueryClient, cambio: Partial<Yo>) {
  queryClient.setQueryData(sesionQuery.queryKey, (yo) => yo && { ...yo, ...cambio })
  olvidarDatos(queryClient)
  avisarOtrasPestanas()
}

/** Vuelve a pedir quién es, por si el servidor cambió algo más. */
export function releerSesion(queryClient: QueryClient) {
  return queryClient.invalidateQueries({ queryKey: sesionQuery.queryKey })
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
    // Falta un paso del primer ingreso, o dejó de ser administrador: lo dice /api/me.
    else if (
      error instanceof ErrorApi &&
      ['cambiar_password', 'falta_token', 'no_autorizado'].includes(error.codigo)
    ) {
      void queryClient.invalidateQueries({ queryKey: sesionQuery.queryKey })
    }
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
  const queryClient = useQueryClient()
  useEffect(() => {
    const canal = new BroadcastChannel(CANAL)
    canal.onmessage = () => void queryClient.invalidateQueries({ queryKey: sesionQuery.queryKey })
    return () => canal.close()
  }, [queryClient])
  return useQuery(sesionQuery)
}

export function useLogin() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (credenciales: { usuario: string; password: string }) => {
      await resolver(api.POST('/api/auth/login', { body: credenciales }))
      avisarOtrasPestanas()
      const yo = await queryClient.fetchQuery(sesionQuery)
      if (yo === null) throw new ErrorApi('login_sin_sesion')
    },
    // No conservar la contraseña en la caché de mutaciones.
    gcTime: 0,
  })
}

export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => resolver(api.POST('/api/auth/logout')),
    onSuccess: () => {
      avisarOtrasPestanas()
      return cerrar(queryClient)
    },
  })
}
