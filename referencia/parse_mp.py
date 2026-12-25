#!/usr/bin/env python3
# Normaliza resúmenes Mastercard de Mercado Pago en PDF a CSV.
# Requiere: pdftotext (poppler).
# Uso: python3 parse_mp.py <salida.csv> [--anio AAAA] <resumen1.pdf> [resumen2.pdf ...]
#   --anio: año del cierre (opcional; por defecto el año actual). Los PDFs de MP no traen el año.
# Reglas: pagos -> tarjeta 0000, consumos -> últimos 4 de la tarjeta (variable de entorno MP_CARD_LAST4); misma regla de cuotas que parse_visa.py.
# Controla total periodo anterior + movimientos vs total a pagar del PDF.
import re, sys, subprocess, calendar, datetime as dt
MES={'ene':1,'feb':2,'mar':3,'abr':4,'may':5,'jun':6,'jul':7,'ago':8,'sep':9,'oct':10,'nov':11,'dic':12}
MESL={'enero':1,'febrero':2,'marzo':3,'abril':4,'mayo':5,'junio':6,'julio':7,'agosto':8,'septiembre':9,'setiembre':9,'octubre':10,'noviembre':11,'diciembre':12}
import os
CARD=os.environ.get('MP_CARD_LAST4','0000')
args=sys.argv[1:]; YEAR=dt.date.today().year
if '--anio' in args:
    i=args.index('--anio'); YEAR=int(args[i+1]); del args[i:i+2]
num=lambda s: float(s.replace('$','').replace(' ','').replace('.','').replace(',','.'))
rx=re.compile(r'^\s*(\d{1,2})/([a-z]{3})\s+(.+?)\s{2,}(?:(\d+)\s+de\s+(\d+)\s+)?(?:(\d{5,7})\s+)?(-?)\$\s*([\d.]+,\d\d)\s*(?:US\$.*)?$')
def parse(pdf):
    t=subprocess.run(["pdftotext","-layout",pdf,"-"],capture_output=True,text=True).stdout.splitlines()
    def cierre(lbl):
        m=next(re.search(lbl+r'\s+(\d{1,2}) de (\w+)',l) for l in t if re.search(lbl+r'\s+\d',l))
        return int(m[1]),MESL[m[2]]
    da,ma=cierre('Cierre actual'); di,mi=cierre('Cierre anterior')
    fin=dt.date(YEAR,ma,da); ini=dt.date(YEAR if mi<=ma else YEAR-1,mi,di)
    rows=[]; prev=None; total=None
    for l in t:
        if total is None:
            m=re.match(r'\s*Total a pagar\s+\$\s*([\d.]+,\d\d)',l)
            if m and 'US$' in l: total=num(m[1])
        r=rx.match(l)
        if not r: continue
        d,mo,desc,cq,ct,op,neg,imp=r.groups()
        if mo not in MES: continue
        if 'Total a pagar del periodo anterior' in desc: prev=num(imp); continue
        y=fin.year if MES[mo]<=fin.month else fin.year-1
        f=dt.date(y,MES[mo],int(d)); cuota=f"{int(cq):02d}/{int(ct):02d}" if cq else ''
        if cuota and f<ini:
            y_,m_=ini.year,ini.month
            while True:
                f2=dt.date(y_,m_,min(f.day,calendar.monthrange(y_,m_)[1]))
                if f2>=ini: break
                y_,m_=(y_+1,1) if m_==12 else (y_,m_+1)
            f=f2
        val=-num(imp) if neg else num(imp)
        rows.append([CARD if op else '0000',f.strftime('%d/%m/%Y'),desc.strip(),cuota,op.zfill(7) if op else '','Pesos',val])
    s=(prev or 0)+sum(r[6] for r in rows)
    print(f"  {pdf}: {len(rows)} registros | periodo {ini:%d/%m/%Y}-{fin:%d/%m/%Y} | ant+movs={s:,.2f} vs total PDF={total:,.2f} {'OK' if abs(s-total)<0.01 else 'DIFERENCIA'}",file=sys.stderr)
    return fin,rows
def amt(v):
    t=f"{v:,.2f}"; return t[:-3] if t.endswith('.00') else t
if len(args)<2: sys.exit('Uso: python3 parse_mp.py <salida.csv> [--anio AAAA] <resumen1.pdf> [...]')
out=args[0]; res=sorted(parse(p) for p in args[1:])
lines=["Numero Tarjeta;Fecha Origen;Establecimiento;Numero Comprobante;Moneda;Importe"]
for _,rows in res:
    for c,f,e,q,n,m,i in rows: lines.append(f"XXXX XXXX XXXX {c};{f};{e.ljust(33)}{q};{n.ljust(10)};{m};{amt(i)}")
open(out,"w",encoding="utf-8").write("\n".join(lines)+"\n")
print(f"  total: {len(lines)-1} -> {out}",file=sys.stderr)
