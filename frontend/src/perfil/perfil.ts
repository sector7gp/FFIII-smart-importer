import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api, resolver } from '../api/cliente'
import { actualizarSesion, releerSesion } from '../sesion/sesion'

// En las dos, gcTime 0: la contraseña y el token no quedan en la caché de mutaciones.

export function useCambiarPassword() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: { actual: string; nueva: string }) =>
      resolver(api.PUT('/api/me/password', { body })),
    onSuccess: () => actualizarSesion(queryClient, { debe_cambiar_password: false }),
    gcTime: 0,
  })
}

/** `onGuardado` recibe el email del usuario de Firefly al que pertenece el token. */
export function useGuardarToken(onGuardado: (email: string) => void) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (token: string) => resolver(api.PUT('/api/me/token', { body: { token } })),
    onSuccess: ({ usuario_firefly }) => {
      onGuardado(usuario_firefly)
      actualizarSesion(queryClient, { tiene_token: true })
      // Con otro usuario de Firefly cambia el nombre por defecto.
      void releerSesion(queryClient)
    },
    gcTime: 0,
  })
}

/** `null` vuelve al nombre por defecto. */
export function useCambiarNombre(onGuardado: () => void) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (nombre: string | null) =>
      resolver(api.PUT('/api/me/nombre', { body: { nombre } })),
    onSuccess: (yo) => {
      onGuardado()
      actualizarSesion(queryClient, yo)
    },
  })
}

const MINIMO_CARACTERES = 12
const MAXIMO_BYTES = 72

export type ProblemaPassword = 'corta' | 'larga' | 'igual' | 'distintas'

/** Los requisitos de docs/api.md, para avisar antes de mandarla. */
export function problemaPassword(
  actual: string,
  nueva: string,
  repetida: string,
): ProblemaPassword | null {
  if ([...nueva].length < MINIMO_CARACTERES) return 'corta'
  if (new TextEncoder().encode(nueva).length > MAXIMO_BYTES) return 'larga'
  if (nueva === actual) return 'igual'
  if (nueva !== repetida) return 'distintas'
  return null
}
