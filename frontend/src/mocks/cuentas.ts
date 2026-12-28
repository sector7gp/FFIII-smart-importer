import { http, HttpResponse } from 'msw'
import type { Configuracion, Cuenta, CuentaConfigurada, DatosCuenta } from '../api/esquema'
import { errorApi } from './error'
import { sinSesion, usuarioMock } from './sesion'
import { subidasDe } from './subidas'

type Guardada = Pick<Configuracion, 'configuradas' | 'disponibles'>

const FORMATOS: Configuracion['formatos'] = [
  { formato: 'visa_galicia_v1', nombre: 'Visa Galicia, hasta abril de 2026 (PDF)', tarjeta: true },
  { formato: 'visa_galicia_v2', nombre: 'Visa Galicia, desde mayo de 2026 (PDF)', tarjeta: true },
  { formato: 'visa_nacion', nombre: 'Visa Nación (PDF)', tarjeta: true },
  { formato: 'mp_mastercard_pdf', nombre: 'Mastercard de Mercado Pago (PDF)', tarjeta: true },
  { formato: 'galicia_xlsx', nombre: 'Banco Galicia (Excel)', tarjeta: false },
  { formato: 'bna_csv', nombre: 'Banco Nación (CSV)', tarjeta: false },
  { formato: 'mp_csv', nombre: 'Mercado Pago (CSV)', tarjeta: false },
  { formato: 'payoneer_csv', nombre: 'Payoneer (CSV)', tarjeta: false },
]

const cuenta = (
  clave: string,
  nombre: string,
  ff3_id: string,
  formatos: string[],
  resto: Partial<CuentaConfigurada> = {},
): CuentaConfigurada => ({
  clave,
  ff3_id,
  nombre,
  moneda: 'ARS',
  formatos,
  tarjetas: [],
  identificadores: [],
  pagos_desde: {},
  transferencias: [],
  ...resto,
})

function crear(usuario: string): Guardada {
  if (usuario === 'usuario1') {
    return {
      configuradas: [
        cuenta('galicia_ca', 'Caja de ahorro Galicia', '101', ['galicia_xlsx'], {
          identificadores: ['1234567'],
          transferencias: [
            { match: '^PAGO TARJETA VISA', cuenta: 'visa_galicia' },
            { match: 'FIMA (PREMIUM|AHORRO)', cuenta: 'fima' },
          ],
        }),
        cuenta('visa_galicia', 'Visa Galicia', '102', ['visa_galicia_v1', 'visa_galicia_v2'], {
          tarjetas: ['1234'],
          pagos_desde: { ARS: 'galicia_ca' },
        }),
        cuenta('mp_cuenta', 'Mercado Pago', '104', ['mp_csv']),
        cuenta('mp_ahorro', 'Mercado Pago ahorro', '105', ['mp_csv']),
        cuenta('payoneer', 'Payoneer', '106', ['payoneer_csv'], { moneda: 'USD' }),
        cuenta('fima', 'Fondo Fima', '107', []),
      ],
      disponibles: [{ ff3_id: '103', nombre: 'Caja de ahorro nueva', moneda: 'ARS' }],
    }
  }
  if (usuario === 'usuario2') {
    // Otras cuentas: así se ve qué pasa con los archivos del otro.
    return {
      configuradas: [
        cuenta('nacion_ca', 'Caja de ahorro Nación', '201', ['bna_csv']),
        cuenta('visa_nacion', 'Visa Nación', '202', ['visa_nacion'], { tarjetas: ['5678'] }),
      ],
      disponibles: [],
    }
  }
  return {
    configuradas: [],
    disponibles: [
      { ff3_id: '301', nombre: 'Caja de ahorro', moneda: 'ARS' },
      { ff3_id: '302', nombre: 'Tarjeta Visa', moneda: 'ARS' },
    ],
  }
}

let porUsuario: Record<string, Guardada> = {}

export function reiniciarCuentasMock() {
  porUsuario = {}
}

export const configuracionDe = (usuario: string) => (porUsuario[usuario] ??= crear(usuario))

export function cuentasDe(usuario: string): Cuenta[] {
  return configuracionDe(usuario).configuradas.map(({ clave, nombre, moneda, formatos }) => ({
    clave,
    nombre,
    moneda,
    formatos,
  }))
}

function invalido(campo: string, mensaje: string) {
  return errorApi(422, 'validacion', 'Hay datos inválidos.', { campos: { [campo]: mensaje } })
}

function problema(datos: DatosCuenta, clave: string | null, configuradas: CuentaConfigurada[]) {
  for (const campo of [
    'formatos',
    'tarjetas',
    'identificadores',
    'pagos_desde',
    'transferencias',
  ] as const) {
    if (datos[campo] === undefined) return invalido(campo, 'Falta este campo.')
  }
  if (!datos.tarjetas.every((tarjeta) => /^\d{4}$/.test(tarjeta))) {
    return invalido('tarjetas', 'Van los últimos 4 dígitos de cada tarjeta.')
  }
  if (datos.identificadores.some((texto) => texto.replace(/[^\p{L}\p{N}]/gu, '').length < 4)) {
    return invalido('identificadores', 'Cada uno tiene que tener 4 letras o números.')
  }
  const esOtra = (nombrada: string) =>
    nombrada !== clave && configuradas.some((otra) => otra.clave === nombrada)
  if (!Object.values(datos.pagos_desde).every(esOtra)) {
    return invalido('pagos_desde', 'Tiene que ser otra de tus cuentas.')
  }
  if (!datos.transferencias.every((regla) => esOtra(regla.cuenta))) {
    return invalido('transferencias', 'Tiene que ser otra de tus cuentas.')
  }
  return undefined
}

function noEncontrada() {
  return errorApi(404, 'no_encontrado', 'La cuenta no existe.')
}

export const handlersCuentas = [
  http.get('/api/cuentas', () => {
    const usuario = usuarioMock()
    return usuario === undefined ? sinSesion() : HttpResponse.json({ cuentas: cuentasDe(usuario) })
  }),

  http.get('/api/configuracion/cuentas', () => {
    const usuario = usuarioMock()
    if (usuario === undefined) return sinSesion()
    return HttpResponse.json({ ...configuracionDe(usuario), formatos: FORMATOS })
  }),

  http.post('/api/configuracion/cuentas', async ({ request }) => {
    const usuario = usuarioMock()
    if (usuario === undefined) return sinSesion()
    const { ff3_id, ...datos } = (await request.json()) as DatosCuenta & { ff3_id: string }
    const guardada = configuracionDe(usuario)
    const disponible = guardada.disponibles.find((otra) => otra.ff3_id === ff3_id)
    if (!disponible) return invalido('ff3_id', 'Elegí una de las cuentas disponibles.')
    const error = problema(datos, null, guardada.configuradas)
    if (error) return error
    const clave = disponible.nombre.toLowerCase().replace(/[^a-z0-9]+/g, '_')
    const nueva: CuentaConfigurada = { clave, ...disponible, ...datos }
    porUsuario[usuario] = {
      configuradas: [...guardada.configuradas, nueva],
      disponibles: guardada.disponibles.filter((otra) => otra !== disponible),
    }
    return HttpResponse.json(nueva, { status: 201 })
  }),

  http.put('/api/configuracion/cuentas/:clave', async ({ request, params }) => {
    const usuario = usuarioMock()
    if (usuario === undefined) return sinSesion()
    const guardada = configuracionDe(usuario)
    const anterior = guardada.configuradas.find(({ clave }) => clave === params.clave)
    if (!anterior) return noEncontrada()
    const datos = (await request.json()) as DatosCuenta
    const error = problema(datos, anterior.clave, guardada.configuradas)
    if (error) return error
    const nueva: CuentaConfigurada = { ...anterior, ...datos }
    porUsuario[usuario] = {
      ...guardada,
      configuradas: guardada.configuradas.map((otra) => (otra === anterior ? nueva : otra)),
    }
    return HttpResponse.json(nueva)
  }),

  http.delete('/api/configuracion/cuentas/:clave', ({ params }) => {
    const usuario = usuarioMock()
    if (usuario === undefined) return sinSesion()
    const { configuradas, disponibles } = configuracionDe(usuario)
    const quitada = configuradas.find(({ clave }) => clave === params.clave)
    if (!quitada) return noEncontrada()
    const { clave, ff3_id, nombre, moneda } = quitada
    const enUso =
      subidasDe(usuario).some((subida) => subida.cuenta === clave) ||
      configuradas.some(
        (otra) =>
          Object.values(otra.pagos_desde).includes(clave) ||
          otra.transferencias.some((regla) => regla.cuenta === clave),
      )
    if (enUso) {
      return errorApi(
        409,
        'cuenta_en_uso',
        'La cuenta tiene subidas o la usa otra cuenta. Podés dejarla sin formatos.',
      )
    }
    porUsuario[usuario] = {
      configuradas: configuradas.filter((otra) => otra !== quitada),
      disponibles: ff3_id === null ? disponibles : [...disponibles, { ff3_id, nombre, moneda }],
    }
    return new HttpResponse(null, { status: 204 })
  }),
]
