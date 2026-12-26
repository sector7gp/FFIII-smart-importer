import type { Subida } from '../api/esquema'
import { formatearImporte } from '../formato/formato'
import { useTextos } from '../i18n/idioma'

export function ControlSaldo({ subida: { control_saldo, estado } }: { subida: Subida }) {
  const t = useTextos()
  if (control_saldo === null) {
    const seLeyo = estado === 'listo_para_revisar' || estado === 'cargando' || estado === 'cargado'
    return seLeyo ? t.saldo.sinSaldos : '—'
  }
  return control_saldo.map(({ moneda, cierra, diferencia }) =>
    cierra ? (
      <div key={moneda}>{t.saldo.cierra(moneda)}</div>
    ) : (
      <div key={moneda} className="error">
        {t.saldo.noCierra(moneda, formatearImporte(diferencia, moneda))}
      </div>
    ),
  )
}
