import type { Subida } from '../api/esquema'
import { formatearImporte } from '../formato/formato'

export function ControlSaldo({ subida: { control_saldo, estado } }: { subida: Subida }) {
  if (control_saldo === null) {
    const seLeyo = estado === 'listo_para_revisar' || estado === 'cargando' || estado === 'cargado'
    return seLeyo ? 'El archivo no trae saldos' : '—'
  }
  return control_saldo.map(({ moneda, cierra, diferencia }) =>
    cierra ? (
      <div key={moneda}>{moneda}: cierra</div>
    ) : (
      <div key={moneda} className="error">
        {moneda}: no cierra, diferencia de {formatearImporte(diferencia, moneda)}
      </div>
    ),
  )
}
