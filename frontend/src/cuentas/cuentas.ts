import { queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, resolver } from '../api/cliente'
import type { Configuracion, CuentaConfigurada, CuentaDisponible, DatosCuenta } from '../api/esquema'

const configuracionQuery = queryOptions({
  queryKey: ['configuracion'],
  queryFn: () => resolver(api.GET('/api/configuracion/cuentas')),
})

export const useConfiguracion = () => useQuery(configuracionQuery)

/** Solo lo editable. El PUT reemplaza todo: lo que no se mande, se pierde. */
export function datosDe(cuenta: CuentaConfigurada): DatosCuenta {
  const { formatos, tarjetas, identificadores, pagos_desde, transferencias } = cuenta
  return { formatos, tarjetas, identificadores, pagos_desde, transferencias }
}

/** Aplica el cambio a lo ya leído, para no editar después sobre datos viejos, y vuelve a leer. */
function useActualizarConfiguracion() {
  const queryClient = useQueryClient()
  return (cambio: (configuracion: Configuracion) => Configuracion) => {
    queryClient.setQueryData(configuracionQuery.queryKey, (actual) => actual && cambio(actual))
    void queryClient.invalidateQueries({ queryKey: configuracionQuery.queryKey })
    queryClient.removeQueries({ queryKey: ['cuentas'] })
  }
}

/** Agrega la cuenta si todavía no está configurada; si no, la cambia. */
export function useGuardarCuenta(
  cuenta: CuentaConfigurada | CuentaDisponible,
  onGuardada: () => void,
) {
  const actualizar = useActualizarConfiguracion()
  return useMutation({
    mutationFn: (datos: DatosCuenta) =>
      'clave' in cuenta
        ? resolver(
            api.PUT('/api/configuracion/cuentas/{clave}', {
              params: { path: { clave: cuenta.clave } },
              body: datos,
            }),
          )
        : resolver(
            api.POST('/api/configuracion/cuentas', { body: { ff3_id: cuenta.ff3_id, ...datos } }),
          ),
    onSuccess: (guardada) => {
      onGuardada()
      actualizar(({ configuradas, disponibles, ...resto }) => ({
        ...resto,
        configuradas: configuradas.some(({ clave }) => clave === guardada.clave)
          ? configuradas.map((otra) => (otra.clave === guardada.clave ? guardada : otra))
          : [...configuradas, guardada],
        disponibles: disponibles.filter(({ ff3_id }) => ff3_id !== guardada.ff3_id),
      }))
    },
  })
}

export function useQuitarCuenta(clave: string, onQuitada: () => void) {
  const actualizar = useActualizarConfiguracion()
  return useMutation({
    mutationFn: () =>
      resolver(api.DELETE('/api/configuracion/cuentas/{clave}', { params: { path: { clave } } })),
    onSuccess: () => {
      onQuitada()
      actualizar(({ configuradas, ...resto }) => ({
        ...resto,
        configuradas: configuradas.filter((otra) => otra.clave !== clave),
      }))
    },
  })
}
