#!/usr/bin/env python3
# Normaliza resúmenes Visa Galicia en el formato NUEVO (desde ~mayo 2026: "CONSOLIDADO" / "DETALLE DEL CONSUMO").
# Requiere: pdftotext (poppler).
# Uso: python3 parse_galicia.py <salida.csv> <resumen1.pdf> [resumen2.pdf ...]
# Reglas: pagos, transferencia de deuda, devoluciones y cargos de cierre -> tarjeta 0000;
# cuotas de compras anteriores al período -> mismo día, primer mes dentro del período (cierre anterior..cierre actual).
# Controla saldo anterior + movimientos vs TOTAL A PAGAR (por moneda).
import re, sys, subprocess, calendar, datetime as dt
MES={'Ene':1,'Feb':2,'Mar':3,'Abr':4,'May':5,'Jun':6,'Jul':7,'Ago':8,'Sep':9,'Oct':10,'Nov':11,'Dic':12}
num=lambda s:float(s.replace('.','').replace(',','.'))
rx=re.compile(r'^\s*(\d\d)-(\d\d)-(\d\d)\s+(?:[*KFE]\s+)?(.+?)\s{2,}(?:(\d\d/\d\d)\s+)?(?:(\d{6})\s+)?(-?[\d.]+,\d\d)\s*$')
def parse(pdf):
    t=subprocess.run(["pdftotext","-layout",pdf,"-"],capture_output=True,text=True).stdout.splitlines()
    fechas=next(re.findall(r'(\d\d)-(\w{3})-(\d\d)',l) for l in t if len(re.findall(r'\d\d-\w{3}-\d\d',l))>=4)
    ini,fin=[dt.date(2000+int(y),MES[m],int(d)) for d,m,y in fechas[:3:2]]
    rows=[]; pend=[]; mid=None; ant=act=None; seen_card=False
    for l in t:
        if re.search(r'PESOS\s+D[ÓO]LARES',l):
            mid=(l.index('PESOS')+5+re.search(r'D[ÓO]LARES',l).end())/2; continue
        m=re.match(r'\s+SALDO ANTERIOR\s+(-?[\d.]+,\d\d)\s+(-?[\d.]+,\d\d)',l)
        if m: ant=(num(m[1]),num(m[2])); continue
        m=re.search(r'TOTAL A PAGAR\s+(-?[\d.]+,\d\d)\s+(-?[\d.]+,\d\d)',l)
        if m: act=(num(m[1]),num(m[2])); continue
        m=re.search(r'TARJETA (\d{4}) Total Consumos',l)
        if m:
            for r in pend: r[0]=m[1]
            rows+=pend; pend=[]; seen_card=True; continue
        if mid is None: continue
        # transferencia de deuda: pesos y dolares en la misma linea
        m=re.match(r'^\s*(\d\d)-(\d\d)-(\d\d)\s+(TRANSFERENCIA DEUDA.*?)\s{2,}(-?[\d.]+,\d\d)\s+(-?[\d.]+,\d\d)\s*$',l)
        if m:
            f=dt.date(2000+int(m[3]),int(m[2]),int(m[1])).strftime('%d/%m/%Y'); d=re.sub(r'\s+',' ',m[4])
            rows+= [['0000',f,d,'','','Pesos',num(m[5])],['0000',f,d,'','','Dolares',num(m[6])]]; continue
        r=rx.match(l)
        if not r: continue
        d,mo,y,desc,cuota,comp,imp=r.groups()
        moneda='Dolares' if len(l.rstrip())>mid else 'Pesos'
        desc=re.sub(r'\s*USD\s+[\d.]+,\d\d\s*$','',desc).strip()
        f=dt.date(2000+int(y),int(mo),int(d))
        if cuota and f<ini:
            y_,m_=ini.year,ini.month
            while True:
                f2=dt.date(y_,m_,min(f.day,calendar.monthrange(y_,m_)[1]))
                if f2>=ini: break
                y_,m_=(y_+1,1) if m_==12 else (y_,m_+1)
            f=f2
        row=[None if (comp and not seen_card) else '0000',f.strftime('%d/%m/%Y'),desc,cuota or '',comp.zfill(7) if comp else '',moneda,num(imp)]
        (pend if row[0] is None else rows).append(row)
    rows+=pend
    for r in rows:
        if r[0] is None: r[0]='????'
    for cur,ix in (('Pesos',0),('Dolares',1)):
        s=ant[ix]+sum(r[6] for r in rows if r[5]==cur)
        print(f"  {pdf} {cur}: saldo ant + movs = {s:,.2f} | total PDF = {act[ix]:,.2f} {'OK' if abs(s-act[ix])<0.01 else 'DIFERENCIA'}",file=sys.stderr)
    print(f"  {pdf}: {len(rows)} registros | periodo {ini:%d/%m/%Y}-{fin:%d/%m/%Y}",file=sys.stderr)
    return rows
def amt(v):
    t=f"{v:,.2f}"; return t[:-3] if t.endswith('.00') else t
out=sys.argv[1]; rows=[]
for p in sys.argv[2:]: rows+=parse(p)
lines=["Numero Tarjeta;Fecha Origen;Establecimiento;Numero Comprobante;Moneda;Importe"]
for c,f,e,q,n,m,i in rows: lines.append(f"XXXX XXXX XXXX {c};{f};{e.ljust(33)}{q};{n.ljust(10)};{m};{amt(i)}")
open(out,"w",encoding="utf-8").write("\n".join(lines)+"\n")
print(f"  total: {len(rows)} -> {out}",file=sys.stderr)
