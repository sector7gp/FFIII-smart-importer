import { queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, resolver } from '../api/cliente'
import type { Subida } from '../api/esquema'

const subidasQuery = queryOptions({
  queryKey: ['subidas'],
  queryFn: async () => (await resolver(api.GET('/api/subidas'))).subidas,
  refetchInterval: ({ state }) => (state.data?.some(enCurso) ? 2000 : false),
})

function enCurso({ estado }: Subida) {
  return estado === 'detectando' || estado === 'cargando'
}

export function useSubidas() {
  return useQuery(subidasQuery)
}

export function useCuentas() {
  return useQuery({
    queryKey: ['cuentas'],
    queryFn: async () => (await resolver(api.GET('/api/cuentas'))).cuentas,
    staleTime: Infinity,
  })
}

/** Devuelve el nombre de una cuenta. Sin nombres (Firefly no responde), usa la clave. */
export function useNombreCuenta(): (clave: string) => string {
  const cuentas = useCuentas()
  return (clave) => cuentas.data?.find((cuenta) => cuenta.clave === clave)?.nombre ?? clave
}

/** Mutación que, salga bien o mal, vuelve a pedir la lista: el estado pudo cambiar igual. */
function useMutacionSubidas<Variables>(mutationFn: (variables: Variables) => Promise<unknown>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSettled: () => queryClient.invalidateQueries({ queryKey: subidasQuery.queryKey }),
  })
}

export function useSubirArchivos() {
  return useMutacionSubidas((archivos: File[]) =>
    resolver(
      api.POST('/api/subidas', {
        body: { archivos },
        bodySerializer: (body) => {
          const datos = new FormData()
          for (const archivo of body.archivos) datos.append('archivos', archivo)
          return datos
        },
      }),
    ),
  )
}

export function useAsignarCuenta(id: string) {
  return useMutacionSubidas((cuenta: string) =>
    resolver(api.POST('/api/subidas/{id}/cuenta', { params: { path: { id } }, body: { cuenta } })),
  )
}

export function useDescartar(id: string) {
  return useMutacionSubidas(() =>
    resolver(api.DELETE('/api/subidas/{id}', { params: { path: { id } } })),
  )
}
