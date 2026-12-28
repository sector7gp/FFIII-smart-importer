import { http, HttpResponse } from 'msw'
import type { CambioMovimiento, Categoria, Moneda, Movimiento, Resumen, Subida } from '../api/esquema'
import { cuentasDe } from './cuentas'
import { errorApi } from './error'
import { sinSesion, usuarioMock } from './sesion'
import { estadoInvalido, guardarSubidaMock, noEncontrada, subidasDe } from './subidas'

const CATEGORIAS: Categoria[] = [
  { id: '4', nombre: 'Banco' },
  { id: '2', nombre: 'Movilidad' },
  { id: '1', nombre: 'Salud' },
  { id: '3', nombre: 'Servicios' },
  { id: '5', nombre: 'Supermercado' },
]

const BASE = {
  moneda: 'ARS',
  cuota: null,
  tipo: 'gasto',
  contraparte: null,
  categoria: null,
  categoria_origen: null,
  estado: 'nuevo',
  flags: [],
  cargado: false,
} satisfies Partial<Movimiento>

const MOVIMIENTOS: Movimiento[] = [
  {
    ...BASE,
    id: 'm_1',
    fecha: '2026-12-05',
    descripcion: 'SU PAGO EN PESOS',
    importe: '350000.00',
    tipo: 'transferencia',
    contraparte: 'galicia_ca',
  },
  {
    ...BASE,
    id: 'm_2',
    fecha: '2026-11-25',
    descripcion: 'OSDE 000000000000000',
    importe: '-480984.00',
    categoria: 'Salud',
    categoria_origen: 'regla',
  },
  {
    ...BASE,
    id: 'm_3',
    fecha: '2026-12-03',
    descripcion: 'SUPERMERCADO EJEMPLO',
    importe: '-20200.02',
    categoria: 'Supermercado',
    categoria_origen: 'haiku',
  },
  {
    ...BASE,
    id: 'm_4',
    fecha: '2026-12-14',
    descripcion: 'TIENDA EJEMPLO',
    importe: '-12500.00',
    cuota: '05/12',
    flags: ['sin_categoria'],
  },
  {
    ...BASE,
    id: 'm_5',
    fecha: '2026-11-28',
    descripcion: 'MERPAGO*AUSOL',
    importe: '-1192.99',
    categoria: 'Movilidad',
    categoria_origen: 'cache',
    estado: 'duplicado',
  },
  {
    ...BASE,
    id: 'm_6',
    fecha: '2026-12-10',
    descripcion: 'KIOSCO EJEMPLO',
    importe: '-1000.00',
    categoria: 'Supermercado',
    categoria_origen: 'manual',
    estado: 'excluido',
  },
  {
    ...BASE,
    id: 'm_7',
    fecha: '2026-12-12',
    descripcion: 'SERVICIO WEB EJEMPLO',
    importe: '-6.77',
    moneda: 'USD',
    categoria: 'Servicios',
    categoria_origen: 'regla',
  },
  {
    ...BASE,
    id: 'm_8',
    fecha: '2026-12-17',
    descripcion: 'Ajuste consumos en dólar',
    importe: '0.01',
    tipo: 'ingreso',
    flags: ['ajuste_dolares'],
  },
]
/** Con "pago" en el nombre del archivo, no se sabe desde qué cuenta se pagó `m_1`. */
function movimientosDe({ archivo, cuenta }: Subida): Movimiento[] {
  const otra = { galicia_ca: 'mp_cuenta', visa_nacion: 'nacion_ca' }[cuenta ?? '']
  if (otra) return MOVIMIENTOS.map((m) => (m.id === 'm_1' ? { ...m, contraparte: otra } : m))
  if (!/pago/i.test(archivo)) return MOVIMIENTOS
  return MOVIMIENTOS.map((movimiento) =>
    movimiento.id === 'm_1'
      ? { ...movimiento, tipo: 'ingreso', contraparte: null, flags: ['posible_transferencia'] }
      : movimiento,
  )
}
const esPosible = ({ flags }: Movimiento) => flags.includes('posible_transferencia')

const AJUSTE = MOVIMIENTOS.at(-1)!

/** Deja el ajuste solo si queda algún consumo en dólares (en el mock hay uno). */
function recalcularAjuste(movimientos: Movimiento[]): Movimiento[] {
  const hayDolares = movimientos.some(
    ({ moneda, estado }) => moneda === 'USD' && estado === 'nuevo',
  )
  const sinAjuste = movimientos.filter(({ id }) => id !== AJUSTE.id)
  return hayDolares ? [...sinAjuste, AJUSTE] : sinAjuste
}

// Movimientos de cada subida, por id. En memoria, como las subidas.
let planes: Record<string, Movimiento[]> = {}

export function reiniciarPlanesMock() {
  planes = {}
}

function resumir(movimientos: Movimiento[]): Resumen {
  const nuevos = movimientos.filter(({ estado }) => estado === 'nuevo')
  const delExtracto = nuevos.filter(({ id }) => id !== AJUSTE.id)
  const comunes = delExtracto.filter(({ tipo }) => tipo !== 'transferencia')
  const sumar = (moneda: Moneda, signo: 1 | -1) => {
    const centavos = delExtracto
      .filter((movimiento) => movimiento.moneda === moneda)
      .map(({ importe }) => Math.round(Number(importe) * 100))
      .filter((importe) => Math.sign(importe) === signo)
      .reduce((total, importe) => total + importe, 0)
    return (centavos / 100).toFixed(2)
  }
  return {
    total: movimientos.length,
    nuevos: nuevos.length,
    duplicados: movimientos.filter(({ estado }) => estado === 'duplicado').length,
    excluidos: movimientos.filter(({ estado }) => estado === 'excluido').length,
    transferencias: delExtracto.length - comunes.length,
    sin_categoria: comunes.filter((m) => m.categoria === null && !esPosible(m)).length,
    totales: (['ARS', 'USD'] as const)
      .filter((moneda) => delExtracto.some((movimiento) => movimiento.moneda === moneda))
      .map((moneda) => ({ moneda, entradas: sumar(moneda, 1), salidas: sumar(moneda, -1) })),
  }
}

/** Con "error" en el nombre del archivo, el primer intento no carga `m_4`. */
function terminarCarga(subida: Subida): Subida {
  const conError = /error/i.test(subida.archivo) && subida.resultado === null
  const movimientos = (planes[subida.id] ?? []).map((movimiento) => ({
    ...movimiento,
    cargado:
      movimiento.cargado ||
      (movimiento.estado === 'nuevo' &&
        !esPosible(movimiento) &&
        !(conError && movimiento.id === 'm_4')),
  }))
  planes[subida.id] = movimientos
  const cargados = movimientos.filter(({ cargado }) => cargado).length
  const errores = movimientos
    .filter(({ estado, cargado }) => estado === 'nuevo' && !cargado)
    .map((movimiento) => ({
      movimiento_id: movimiento.id,
      mensaje: esPosible(movimiento)
        ? 'Falta indicar desde qué cuenta se pagó, o que no es una transferencia.'
        : 'Firefly no respondió. Volvé a intentar la carga.',
    }))
  const lotes = subida.resultado?.lotes ?? []
  const enEsteIntento = cargados - lotes.reduce((total, lote) => total + lote.cargados, 0)
  return {
    ...subida,
    estado: errores.length > 0 ? 'listo_para_revisar' : 'cargado',
    cuentas_posibles: cargados > 0 ? [] : subida.cuentas_posibles,
    resultado: {
      finalizado: '2026-12-20T10:32:40-03:00',
      cargados,
      salteados: movimientos.filter(({ estado }) => estado !== 'nuevo').length,
      errores,
      lotes: [
        ...lotes,
        {
          lote_id: `2026-12-20T10-32-lote-00${lotes.length + 1}`,
          creado: '2026-12-20T10:32:31-03:00',
          cargados: enEsteIntento,
          revertido: null,
        },
      ],
    },
  }
}

export const handlersPlan = [
  http.get('/api/categorias', () =>
    usuarioMock() === undefined ? sinSesion() : HttpResponse.json({ categorias: CATEGORIAS }),
  ),

  http.get('/api/subidas/:id/plan', ({ params }) => {
    const usuario = usuarioMock()
    if (usuario === undefined) return sinSesion()
    let subida = subidasDe(usuario).find(({ id }) => id === params.id)
    if (!subida) return noEncontrada()
    // La carga "tarda" hasta la primera consulta posterior.
    if (subida.estado === 'cargando') subida = terminarCarga(subida)
    if (['detectando', 'requiere_cuenta', 'rechazado'].includes(subida.estado)) {
      return estadoInvalido(subida)
    }
    const yaCargada = subida.estado === 'cargado'
    if (subida.resumen === null) delete planes[subida.id] // recién leída, o cambió la cuenta
    const movimientos = (planes[subida.id] ??= movimientosDe(subida).map((movimiento) => ({
      ...movimiento,
      cargado: yaCargada && movimiento.estado === 'nuevo',
    })))
    const conResumen = yaCargada ? subida : { ...subida, resumen: resumir(movimientos) }
    guardarSubidaMock(usuario, conResumen)
    return HttpResponse.json({ subida: conResumen, movimientos })
  }),

  http.post('/api/subidas/:id/cargar', ({ params }) => {
    const usuario = usuarioMock()
    if (usuario === undefined) return sinSesion()
    const subida = subidasDe(usuario).find(({ id }) => id === params.id)
    if (!subida) return noEncontrada()
    if (subida.estado !== 'listo_para_revisar' || subida.resumen === null) {
      return estadoInvalido(subida)
    }
    const cargando: Subida = { ...subida, estado: 'cargando' }
    guardarSubidaMock(usuario, cargando)
    return HttpResponse.json(cargando, { status: 202 })
  }),

  http.patch('/api/subidas/:id/movimientos/:mid', async ({ params, request }) => {
    const usuario = usuarioMock()
    if (usuario === undefined) return sinSesion()
    const subida = subidasDe(usuario).find(({ id }) => id === params.id)
    const movimientos = subida && planes[subida.id]
    const anterior = movimientos?.find(({ id }) => id === params.mid)
    if (!subida || !movimientos || !anterior) return noEncontrada()
    if (
      subida.estado !== 'listo_para_revisar' ||
      anterior.estado === 'duplicado' ||
      anterior.cargado ||
      anterior.id === AJUSTE.id
    ) {
      return estadoInvalido(subida)
    }

    const { categoria, excluido, contraparte } = (await request.json()) as CambioMovimiento
    const movimiento = { ...anterior }
    if (contraparte !== undefined) {
      if (
        contraparte !== null &&
        (contraparte === subida.cuenta || !cuentasDe(usuario).some(({ clave }) => clave === contraparte))
      ) {
        return errorApi(422, 'validacion', 'La cuenta no es válida.', {
          campos: { contraparte: 'No es otra cuenta del usuario.' },
        })
      }
      const tipoSinTransferencia = movimiento.importe.startsWith('-') ? 'gasto' : 'ingreso'
      movimiento.tipo = contraparte === null ? tipoSinTransferencia : 'transferencia'
      movimiento.contraparte = contraparte
      movimiento.categoria = null
      movimiento.categoria_origen = null
      movimiento.flags = contraparte === null ? ['sin_categoria'] : []
    }
    if (categoria !== undefined) {
      if (movimiento.tipo === 'transferencia') {
        return errorApi(422, 'validacion', 'Una transferencia no lleva categoría.', {
          campos: { categoria: 'Una transferencia no lleva categoría.' },
        })
      }
      if (categoria !== null && !CATEGORIAS.some(({ nombre }) => nombre === categoria)) {
        return errorApi(422, 'validacion', 'La categoría no existe en Firefly.', {
          campos: { categoria: `No existe la categoría «${categoria}».` },
        })
      }
      movimiento.categoria = categoria
      movimiento.categoria_origen = categoria === null ? null : 'manual'
      movimiento.flags = categoria === null ? ['sin_categoria'] : []
    }
    if (excluido !== undefined) movimiento.estado = excluido ? 'excluido' : 'nuevo'

    const actualizados = recalcularAjuste(
      movimientos.map((m) => (m === anterior ? movimiento : m)),
    )
    planes[subida.id] = actualizados
    const resumen = resumir(actualizados)
    guardarSubidaMock(usuario, { ...subida, resumen })
    return HttpResponse.json({ movimiento, resumen })
  }),
]
