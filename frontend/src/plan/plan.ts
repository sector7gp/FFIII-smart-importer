import {
  queryOptions,
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { api, resolver } from '../api/cliente'
import type { CambioMovimiento, Movimiento, Plan, Subida } from '../api/esquema'

function planQuery(id: string) {
  return queryOptions({
    queryKey: ['plan', id],
    queryFn: async () =>
      (await resolver(api.GET('/api/subidas/{id}/plan', { params: { path: { id } } }))) as Plan,
    // Trae la subida y los movimientos juntos: así se sigue una carga en curso.
    refetchInterval: ({ state }) => (state.data?.subida.estado === 'cargando' ? 2000 : false),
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
    mutationKey: ['corregir', id],
    // Las correcciones de una subida van de a una: cada respuesta trae el resumen completo.
    scope: { id: `plan-${id}` },
    mutationFn: (cambio: CambioMovimiento) =>
      resolver(
        api.PATCH('/api/subidas/{id}/movimientos/{mid}', {
          params: { path: { id, mid } },
          // El OpenAPI da `excluido` por obligatorio; el contrato pide mandar solo lo que cambia.
          body: cambio as Required<CambioMovimiento>,
        }),
      ),
    onSuccess: async ({ movimiento, resumen }, { excluido }) => {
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
      // Excluir o incluir un consumo en dólares cambia el ajuste, que no viene en la respuesta.
      if (excluido !== undefined && movimiento.moneda === 'USD') {
        await queryClient.invalidateQueries({ queryKey })
      }
    },
    // El rechazo puede ser porque el plan cambió en otra pestaña.
    onError: () => queryClient.invalidateQueries({ queryKey }),
  })
}

/** Si queda alguna corrección sin guardar. */
export function useCorrigiendo(id: string): boolean {
  return useIsMutating({ mutationKey: ['corregir', id] }) > 0
}

export function useCargar(id: string) {
  const queryClient = useQueryClient()
  const { queryKey } = planQuery(id)
  return useMutation({
    mutationFn: async () =>
      (await resolver(
        api.POST('/api/subidas/{id}/cargar', { params: { path: { id } } }),
      )) as Subida,
    onSuccess: async (subida) => {
      await queryClient.cancelQueries({ queryKey })
      queryClient.setQueryData(queryKey, (plan) => plan && { ...plan, subida })
    },
    // Aunque se haya cortado la conexión, la carga pudo empezar: hay que ver el estado real.
    onError: () => queryClient.invalidateQueries({ queryKey }),
  })
}

/** Cambia la cuenta de una subida ya leída. Si es otra, el back descarta el plan. */
export function useCambiarCuenta(id: string) {
  const queryClient = useQueryClient()
  const navegar = useNavigate()
  const { queryKey } = planQuery(id)
  return useMutation({
    mutationFn: (cuenta: string) =>
      resolver(
        api.POST('/api/subidas/{id}/cuenta', { params: { path: { id } }, body: { cuenta } }),
      ),
    onSuccess: ({ estado }) => {
      void queryClient.invalidateQueries({ queryKey: ['subidas'] })
      if (estado === 'rechazado') {
        // Ya no hay nada para revisar: el motivo se ve en Subir.
        queryClient.removeQueries({ queryKey })
        void navegar('/subir')
      } else {
        // Borra el plan anterior de la pantalla mientras se arma el nuevo.
        void queryClient.resetQueries({ queryKey })
      }
    },
    onError: () => queryClient.invalidateQueries({ queryKey }),
  })
}

export type Filtro = 'todos' | Movimiento['estado'] | 'sin_categoria'

/** El movimiento que agrega el back para compensar los centavos de los consumos en dólares. */
export function esAjuste({ flags }: Movimiento): boolean {
  return flags.includes('ajuste_dolares')
}

/** Parece un pago, pero falta decir desde qué cuenta o que no lo es: así no se carga. */
export function esPosibleTransferencia({ flags }: Movimiento): boolean {
  return flags.includes('posible_transferencia')
}

/** `sin_categoria` cuenta igual que el resumen: solo nuevos, sin transferencias (ni posibles) ni ajuste. */
export function cumpleFiltro(movimiento: Movimiento, filtro: Filtro): boolean {
  if (filtro === 'todos') return true
  if (filtro === 'sin_categoria') {
    const { estado, tipo, categoria } = movimiento
    return (
      estado === 'nuevo' &&
      tipo !== 'transferencia' &&
      categoria === null &&
      !esAjuste(movimiento) &&
      !esPosibleTransferencia(movimiento)
    )
  }
  return movimiento.estado === filtro
}
