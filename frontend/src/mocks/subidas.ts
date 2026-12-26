import { http, HttpResponse } from 'msw'
import type { Cuenta, Subida } from '../api/esquema'
import { errorApi } from './error'
import { sinSesion, usuarioMock } from './sesion'

const CUENTAS: Cuenta[] = [
  { clave: 'galicia_ca', nombre: 'Caja de ahorro Galicia', moneda: 'ARS', formatos: ['galicia_xlsx'] },
  {
    clave: 'visa_galicia',
    nombre: 'Visa Galicia',
    moneda: 'ARS',
    formatos: ['visa_galicia_v1', 'visa_galicia_v2'],
  },
  { clave: 'mp_cuenta', nombre: 'Mercado Pago', moneda: 'ARS', formatos: ['mp_csv'] },
  { clave: 'mp_ahorro', nombre: 'Mercado Pago ahorro', moneda: 'ARS', formatos: ['mp_csv'] },
  { clave: 'payoneer', nombre: 'Payoneer', moneda: 'USD', formatos: ['payoneer_csv'] },
  { clave: 'fima', nombre: 'Fondo Fima', moneda: 'ARS', formatos: [] },
]

// El segundo usuario tiene otras cuentas: así se ve qué pasa con los archivos del otro.
const CUENTAS_USUARIO2: Cuenta[] = [
  { clave: 'nacion_ca', nombre: 'Caja de ahorro Nación', moneda: 'ARS', formatos: ['bna_csv'] },
  { clave: 'visa_nacion', nombre: 'Visa Nación', moneda: 'ARS', formatos: ['visa_nacion'] },
]

export function cuentasDe(usuario: string): Cuenta[] {
  return usuario === 'usuario2' ? CUENTAS_USUARIO2 : CUENTAS
}

const BASE = {
  motivo_rechazo: null,
  formato: null,
  cuenta: null,
  cuenta_asignada_por: null,
  cuentas_posibles: [],
  periodo: null,
  control_saldo: null,
  resumen: null,
  subida_anterior: null,
  resultado: null,
} satisfies Partial<Subida>

/** Qué se detecta, según el nombre del archivo (el contenido no se mira). */
function detectar(archivo: string): Pick<Subida, 'estado'> & Partial<Subida> {
  if (/nacion/i.test(archivo)) {
    return {
      estado: 'rechazado',
      formato: 'visa_nacion',
      motivo_rechazo: {
        codigo: 'cuenta_de_otro_usuario',
        mensaje: 'Este archivo es de la cuenta visa_nacion del otro usuario.',
      },
    }
  }
  if (/no_cierra/i.test(archivo)) {
    return {
      estado: 'rechazado',
      formato: 'visa_galicia_v2',
      cuenta: 'visa_galicia',
      cuenta_asignada_por: 'identificador',
      periodo: { desde: '2026-10-23', hasta: '2026-11-19' },
      motivo_rechazo: {
        codigo: 'saldo_no_cierra',
        mensaje: 'El control de saldo no cierra: hay una diferencia de 1500.00 ARS.',
      },
      control_saldo: [
        {
          moneda: 'ARS',
          saldo_anterior: '280000.00',
          movimientos: '71500.00',
          saldo_actual: '350000.00',
          diferencia: '1500.00',
          cierra: false,
        },
      ],
    }
  }
  if (/visa.*\.pdf$/i.test(archivo)) {
    return {
      estado: 'listo_para_revisar',
      formato: 'visa_galicia_v2',
      cuenta: 'visa_galicia',
      cuenta_asignada_por: 'identificador',
      periodo: { desde: '2026-11-20', hasta: '2026-12-17' },
      control_saldo: [
        {
          moneda: 'ARS',
          saldo_anterior: '350000.00',
          movimientos: '165877.01',
          saldo_actual: '515877.01',
          diferencia: '0.00',
          cierra: true,
        },
        {
          moneda: 'USD',
          saldo_anterior: '0.00',
          movimientos: '6.77',
          saldo_actual: '6.77',
          diferencia: '0.00',
          cierra: true,
        },
      ],
    }
  }
  if (/\.csv$/i.test(archivo)) {
    return {
      estado: 'requiere_cuenta',
      formato: 'mp_csv',
      cuentas_posibles: ['mp_cuenta', 'mp_ahorro'],
    }
  }
  if (/\.xlsx$/i.test(archivo)) {
    return {
      estado: 'listo_para_revisar',
      formato: 'galicia_xlsx',
      cuenta: 'galicia_ca',
      cuenta_asignada_por: 'formato',
      periodo: { desde: '2026-12-01', hasta: '2026-12-18' },
      control_saldo: [
        {
          moneda: 'ARS',
          saldo_anterior: '80000.00',
          movimientos: '-15500.00',
          saldo_actual: '64500.00',
          diferencia: '0.00',
          cierra: true,
        },
      ],
    }
  }
  return {
    estado: 'rechazado',
    motivo_rechazo: { codigo: 'formato_desconocido', mensaje: 'Formato no reconocido.' },
  }
}

function detectarUsuario2(archivo: string): ReturnType<typeof detectar> {
  if (/nacion.*\.pdf$/i.test(archivo)) {
    return {
      estado: 'listo_para_revisar',
      formato: 'visa_nacion',
      cuenta: 'visa_nacion',
      cuenta_asignada_por: 'identificador',
      periodo: { desde: '2026-11-20', hasta: '2026-12-17' },
    }
  }
  const { formato } = detectar(archivo)
  if (formato === 'visa_galicia_v2') {
    return {
      estado: 'rechazado',
      formato,
      motivo_rechazo: {
        codigo: 'cuenta_de_otro_usuario',
        mensaje: 'Este archivo es de la cuenta visa_galicia del otro usuario.',
      },
    }
  }
  if (formato) {
    return {
      estado: 'rechazado',
      formato,
      motivo_rechazo: {
        codigo: 'sin_cuenta_para_formato',
        mensaje: 'No tenés ninguna cuenta que acepte este archivo.',
      },
    }
  }
  return detectar(archivo)
}

const CARGADA: Subida = {
  ...BASE,
  id: 's_80',
  archivo: 'resumen_visa_oct_2026.pdf',
  creada: '2026-10-25T09:30:00-03:00',
  estado: 'cargado',
  formato: 'visa_galicia_v2',
  cuenta: 'visa_galicia',
  cuenta_asignada_por: 'identificador',
  periodo: { desde: '2026-09-25', hasta: '2026-10-22' },
  control_saldo: [
    {
      moneda: 'ARS',
      saldo_anterior: '240000.00',
      movimientos: '40000.00',
      saldo_actual: '280000.00',
      diferencia: '0.00',
      cierra: true,
    },
  ],
  resumen: {
    total: 12,
    nuevos: 11,
    duplicados: 1,
    excluidos: 0,
    transferencias: 1,
    sin_categoria: 0,
    totales: [{ moneda: 'ARS', entradas: '240000.00', salidas: '-275000.00' }],
  },
  resultado: {
    finalizado: '2026-10-25T09:41:12-03:00',
    cargados: 11,
    salteados: 1,
    errores: [],
    lotes: [
      {
        lote_id: '2026-10-25T09-33-lote-001',
        creado: '2026-10-25T09:33:05-03:00',
        cargados: 11,
        revertido: '2026-10-25T09:38:20-03:00',
      },
      {
        lote_id: '2026-10-25T09-41-lote-001',
        creado: '2026-10-25T09:41:03-03:00',
        cargados: 11,
        revertido: null,
      },
    ],
  },
}

// En memoria, de la más nueva a la más vieja: al recargar la página vuelve al estado inicial.
let subidasPorUsuario: Record<string, Subida[]> = {}
let proximoId = 100

export function reiniciarSubidasMock() {
  subidasPorUsuario = {}
}

export function subidasDe(usuario: string): Subida[] {
  return (subidasPorUsuario[usuario] ??= usuario === 'usuario2' ? [] : [CARGADA])
}

export function noEncontrada() {
  return errorApi(404, 'no_encontrado', 'La subida no existe.')
}

export function estadoInvalido({ estado }: Subida) {
  return errorApi(409, 'estado_invalido', 'El estado de la subida no lo permite.', { estado })
}

export function guardarSubidaMock(usuario: string, subida: Subida) {
  subidasPorUsuario[usuario] = subidasDe(usuario).map((s) => (s.id === subida.id ? subida : s))
}

export const handlersSubidas = [
  http.get('/api/cuentas', () => {
    const usuario = usuarioMock()
    if (usuario === undefined) return sinSesion()
    return HttpResponse.json({ cuentas: cuentasDe(usuario) })
  }),

  http.get('/api/subidas', () => {
    const usuario = usuarioMock()
    if (usuario === undefined) return sinSesion()
    return HttpResponse.json({ subidas: subidasDe(usuario) })
  }),

  http.post('/api/subidas', async ({ request }) => {
    const usuario = usuarioMock()
    if (usuario === undefined) return sinSesion()
    const archivos = (await request.formData()).getAll('archivos') as File[]
    if (archivos.length === 0 || archivos.length > 20) {
      const mensaje = 'Hay que subir entre 1 y 20 archivos.'
      return errorApi(422, 'validacion', mensaje, { campos: { archivos: mensaje } })
    }
    const guardadas = subidasDe(usuario)
    const nuevas = archivos.map(({ name }): Subida => {
      const anterior = guardadas.find(({ archivo }) => archivo === name)
      const subida: Subida = {
        ...BASE,
        id: `s_${proximoId++}`,
        archivo: name,
        creada: '2026-12-20T10:15:00-03:00',
        ...(usuario === 'usuario2' ? detectarUsuario2(name) : detectar(name)),
        subida_anterior: anterior
          ? { id: anterior.id, creada: anterior.creada, estado: anterior.estado }
          : null,
      }
      guardadas.unshift(subida)
      return subida
    })
    return HttpResponse.json({ subidas: nuevas }, { status: 201 })
  }),

  http.delete('/api/subidas/:id', ({ params }) => {
    const usuario = usuarioMock()
    if (usuario === undefined) return sinSesion()
    const subida = subidasDe(usuario).find(({ id }) => id === params.id)
    if (!subida) return noEncontrada()
    if (
      subida.estado === 'cargando' ||
      subida.estado === 'cargado' ||
      subida.resultado?.cargados
    )
      return estadoInvalido(subida)
    subidasPorUsuario[usuario] = subidasDe(usuario).filter(({ id }) => id !== params.id)
    return new HttpResponse(null, { status: 204 })
  }),

  http.post('/api/subidas/:id/cuenta', async ({ params, request }) => {
    const usuario = usuarioMock()
    if (usuario === undefined) return sinSesion()
    const subida = subidasDe(usuario).find(({ id }) => id === params.id)
    if (!subida) return noEncontrada()
    if (
      !['requiere_cuenta', 'listo_para_revisar'].includes(subida.estado) ||
      subida.resultado?.cargados
    )
      return estadoInvalido(subida)
    const { cuenta } = (await request.json()) as { cuenta: string }
    if (!subida.cuentas_posibles.includes(cuenta)) {
      return errorApi(422, 'validacion', 'La cuenta no es válida para este archivo.', {
        campos: { cuenta: 'No es una de las cuentas posibles.' },
      })
    }
    const actualizada: Subida = {
      ...subida,
      estado: 'listo_para_revisar',
      cuenta,
      cuenta_asignada_por: 'usuario',
      // Con otra cuenta, el plan se arma de nuevo.
      ...(cuenta !== subida.cuenta && { resumen: null, resultado: null }),
      periodo: { desde: '2026-12-01', hasta: '2026-12-19' },
    }
    guardarSubidaMock(usuario, actualizada)
    return HttpResponse.json(actualizada)
  }),
]
