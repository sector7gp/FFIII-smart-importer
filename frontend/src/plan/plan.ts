import { queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, resolver } from '../api/cliente'
import type { CambioMovimiento, Movimiento } from '../api/esquema'

function planQuery(id: string) {
  return queryOptions({
    queryKey: ['plan', id],
    queryFn: () => resolver(api.GET('/api/subidas/{id}/plan', { params: { path: { id } } })),
  })
}

export function usePlan(id: string) {
  return useQuery(planQuery(id))
}

export function useCategorias() {
  return useQuery({
    queryKey: ['categorias'],
    queryFn: async () => (await resolver(api.GET('/api/categorias'))).categorias,
  })
}

export function useCorregir(id: string, mid: string) {
  const queryClient = useQueryClient()
  const { queryKey } = planQuery(id)
  return useMutation({
    // Las correcciones de una subida van de a una: cada respuesta trae el resumen completo.
    scope: { id: `plan-${id}` },
    mutationFn: (cambio: CambioMovimiento) =>
      resolver(
        api.PATCH('/api/subidas/{id}/movimientos/{mid}', {
          params: { path: { id, mid } },
          body: cambio,
        }),
      ),
    onSuccess: async ({ movimiento, resumen }) => {
      // Un plan pedido antes de la corrección no puede pisarla.
      await queryClient.cancelQueries({ queryKey })
      queryClient.setQueryData(queryKey, (plan) =>
        plan === undefined
          ? undefined
          : {
              subida: { ...plan.subida, resumen },
              movimientos: plan.movimientos.map((m) => (m.id === movimiento.id ? movimiento : m)),
            },
      )
    },
    // El rechazo puede ser porque el plan cambió en otra pestaña.
    onError: () => queryClient.invalidateQueries({ queryKey }),
  })
}

export type Filtro = 'todos' | Movimiento['estado'] | 'sin_categoria'

/** `sin_categoria` cuenta igual que el resumen: solo nuevos, sin transferencias. */
export function cumpleFiltro(movimiento: Movimiento, filtro: Filtro): boolean {
  if (filtro === 'todos') return true
  if (filtro === 'sin_categoria') {
    const { estado, tipo, categoria } = movimiento
    return estado === 'nuevo' && tipo !== 'transferencia' && categoria === null
  }
  return movimiento.estado === filtro
}
