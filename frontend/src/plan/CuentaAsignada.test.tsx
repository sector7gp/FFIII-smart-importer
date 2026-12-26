import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Subida } from '../api/esquema'
import { errorApi } from '../mocks/error'
import { server } from '../mocks/server'
import { iniciarSesionMock } from '../mocks/sesion'
import { renderizar } from '../test/renderizar'

beforeEach(() => iniciarSesionMock('usuario1'))
afterEach(() => vi.restoreAllMocks())

const fila = (nombre: string) => screen.findByRole('row', { name: new RegExp(nombre) })

async function subir(nombre: string) {
  renderizar('/subir')
  await userEvent.upload(
    await screen.findByLabelText(/Arrastrá los extractos/),
    new File(['contenido'], nombre),
  )
}

async function entrar(nombre: string) {
  await userEvent.click(await screen.findByRole('link', { name: `Revisar ${nombre}` }))
  await fila('TIENDA EJEMPLO')
}

/** Sube un archivo con dos cuentas posibles, elige la primera y abre el cambio de cuenta. */
async function abrirCambio() {
  await subir('movimientos.csv')
  const selector = await screen.findByLabelText('Cuenta de movimientos.csv')
  await userEvent.selectOptions(selector, 'mp_cuenta')
  await userEvent.click(screen.getByRole('button', { name: 'Asignar' }))
  await entrar('movimientos.csv')
  await userEvent.click(screen.getByRole('button', { name: 'Cambiar cuenta' }))
}

async function elegirAhorro() {
  await userEvent.selectOptions(screen.getByLabelText('Cuenta de movimientos.csv'), 'mp_ahorro')
  await userEvent.click(screen.getByRole('button', { name: 'Usar esta cuenta' }))
}

test('avisa si la cuenta se asignó por formato, sin ofrecer otra si no hay', async () => {
  await subir('extracto.xlsx')
  expect(await fila('extracto.xlsx')).toHaveTextContent('Cuenta asignada por formato')
  await entrar('extracto.xlsx')
  expect(screen.getByText(/Cuenta asignada por formato/)).toBeVisible()
  expect(screen.getByText(/descartalo desde Subir/)).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Cambiar cuenta' })).not.toBeInTheDocument()
})

test('no avisa nada si el archivo nombra la cuenta', async () => {
  await subir('visa_dic.pdf')
  await entrar('visa_dic.pdf')
  expect(screen.queryByText(/asignada por formato/)).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Cambiar cuenta' })).not.toBeInTheDocument()
})

test('si es por formato y hay otra cuenta posible, se ofrece el cambio', async () => {
  await subir('extracto.xlsx')
  server.use(
    http.get('/api/subidas/:id/plan', async ({ params }) => {
      const { subidas } = (await (await fetch('/api/subidas')).json()) as { subidas: Subida[] }
      const subida = subidas.find(({ id }) => id === params.id)
      return HttpResponse.json({
        subida: { ...subida, cuentas_posibles: ['galicia_ca', 'mp_cuenta'] },
        movimientos: [],
      })
    }),
  )
  await userEvent.click(await screen.findByRole('link', { name: 'Revisar extracto.xlsx' }))
  expect(await screen.findByRole('button', { name: 'Cambiar cuenta' })).toBeVisible()
  expect(screen.getByText(/Cuenta asignada por formato/)).toBeVisible()
  expect(screen.queryByText(/descartalo desde Subir/)).not.toBeInTheDocument()
})

test('cambiar la cuenta pide confirmación y arma el plan de nuevo', async () => {
  const confirmar = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
  await abrirCambio()
  await userEvent.click(screen.getByRole('button', { name: 'Excluir TIENDA EJEMPLO' }))
  await screen.findByRole('button', { name: 'Incluir TIENDA EJEMPLO' })
  const usar = screen.getByRole('button', { name: 'Usar esta cuenta' })
  await waitFor(() => expect(usar).toBeEnabled())

  await elegirAhorro()
  expect(confirmar).toHaveBeenCalledWith(expect.stringContaining('Mercado Pago ahorro'))
  expect(screen.getByRole('button', { name: 'Incluir TIENDA EJEMPLO' })).toBeVisible()

  await elegirAhorro()
  // La corrección se perdió: es otro plan.
  expect(await screen.findByRole('button', { name: 'Excluir TIENDA EJEMPLO' })).toBeVisible()
  expect(screen.getByText('Mercado Pago ahorro', { selector: 'span' })).toBeVisible()
  expect(screen.getByRole('button', { name: 'Cambiar cuenta' })).toBeVisible()
})

test('elegir la misma cuenta no cambia nada', async () => {
  const confirmar = vi.spyOn(window, 'confirm')
  await abrirCambio()
  await userEvent.click(screen.getByRole('button', { name: 'Usar esta cuenta' }))
  expect(screen.getByRole('button', { name: 'Cambiar cuenta' })).toBeVisible()
  expect(confirmar).not.toHaveBeenCalled()
})

test('si la cuenta no coincide, muestra el motivo y no cambia', async () => {
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  await abrirCambio()
  server.use(
    http.post('/api/subidas/:id/cuenta', () =>
      errorApi(409, 'cuenta_no_coincide', 'El archivo no corresponde a la cuenta elegida.'),
    ),
  )
  await elegirAhorro()
  expect(await screen.findByRole('alert')).toHaveTextContent('no corresponde a la cuenta elegida')
  expect(screen.getByText('Mercado Pago', { selector: 'span' })).toBeVisible()
})

test('si con la otra cuenta queda rechazada, vuelve a Subir', async () => {
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  await abrirCambio()
  server.use(
    http.post('/api/subidas/:id/cuenta', () => HttpResponse.json({ estado: 'rechazado' })),
  )
  await elegirAhorro()
  expect(await screen.findByRole('heading', { name: 'Subir extractos' })).toBeVisible()
})
