import { HttpResponse } from 'msw'
import type { CuerpoError } from '../api/esquema'

export function errorApi(status: number, codigo: string, mensaje: string, detalle = {}) {
  return HttpResponse.json<CuerpoError>({ error: { codigo, mensaje, detalle } }, { status })
}
