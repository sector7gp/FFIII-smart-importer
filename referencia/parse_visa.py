#!/usr/bin/env python3
# Normaliza resúmenes Visa (Galicia / Nación) en PDF a CSV.
# Requiere: pdftotext (poppler).
# Uso: python3 parse_visa.py <salida.csv> <resumen1.pdf> [resumen2.pdf ...]
# Reglas: pagos/percepciones sin comprobante -> tarjeta 0000; cuotas de compras
# anteriores al período -> mismo día, primer mes dentro del período (cierre anterior..cierre actual).
# Controla saldo anterior + movimientos vs saldo actual del PDF (por moneda).
import re, sys, subprocess, calendar, datetime as dt
MES={'Ene':1,'Feb':2,'Mar':3,'Abr':4,'May':5,'Jun':6,'Jul':7,'Ago':8,'Sep':9,'Oct':10,'Nov':11,'Dic':12}
rx=re.compile(r'^\s*(\d\d)\.(\d\d)\.(\d\d)\s+(?:(\d{5,7})[A-Z*]?\s+)?(.*?)\s{2,}([\d.]+,\d\d-?)\s*_?\s*$')
num=lambda s:(-1 if s.endswith('-') else 1)*float(s.rstrip('-').replace('.','').replace(',','.'))
def parse(pdf):
    txt=subprocess.run(["pdftotext","-layout",pdf,"-"],capture_output=True,text=True).stdout.splitlines()
    m=next(re.search(r'CIERRE ANTERIOR\s+(\d\d) (\w{3}) (\d\d)',l) for l in txt if 'CIERRE ANTERIOR' in l)
    ini=dt.date(2000+int(m[3]),MES[m[2]],int(m[1]))
    rows=[]; pending=[]; mid=None; chk={}
    for l in txt:
        if 'DETALLE DE TRANSACCION' in l:
            pe=l.index('PESOS')+5; de=l.index('DOLARES')+7; mid=(pe+de)/2; continue
        t=re.search(r'Tarjeta (\d{4}) Total Consumos.*?\s([\d.]+,\d\d)\s+([\d.]+,\d\d)',l)
        if t:
            for r in pending: r[0]=t[1]
            rows+=pending; pending=[]; chk['tarjeta']=(t[1],num(t[2]),num(t[3])); continue
        s=re.search(r'SALDO ACTUAL\s+\$\s+([\d.]+,\d\d)(?:\s+U\$S\s+([\d.]+,\d\d))?',l)
        if s: chk['actual']=(num(s[1]),num(s[2] or '0,00'))
        s=re.match(r'\s+SALDO ANTERIOR\s+([\d.]+,\d\d)\s+([\d.]+,\d\d)',l)
        if s: chk['anterior']=(num(s[1]),num(s[2])); continue
        r=rx.match(l)
        if not r or mid is None: continue
        d,mo,y,comp,desc,imp=r.groups()
        moneda='Dolares' if len(l.rstrip(' _'))>mid else 'Pesos'
        desc=re.sub(r'\s*USD\s+[\d.]+,\d\d\s*$','',desc).strip()
        cuota=''
        c=re.search(r'\s*Cuota\s+(\d\d/\d\d)\s*$',desc)
        if c: cuota=c[1]; desc=desc[:c.start()].strip()
        f=dt.date(2000+int(y),int(mo),int(d))
        if cuota and f<ini:  # cuota de compra anterior: mismo dia, primer mes que caiga dentro del periodo
            y_,m_=ini.year,ini.month
            while True:
                f2=dt.date(y_,m_,min(f.day,calendar.monthrange(y_,m_)[1]))
                if f2>=ini: break
                y_,m_=(y_+1,1) if m_==12 else (y_,m_+1)
            f=f2
        row=['0000' if comp is None else None,f.strftime('%d/%m/%Y'),desc,cuota,comp.zfill(7) if comp else '',moneda,imp]
        (rows if comp is None else pending).append(row)
    rows+=pending
    # controles
    for cur,ix in (('Pesos',0),('Dolares',1)):
        tot=chk['anterior'][ix]+sum(num(r[6]) for r in rows if r[5]==cur)
        print(f"  {pdf} {cur}: saldo ant + movs = {tot:,.2f} | saldo actual PDF = {chk['actual'][ix]:,.2f} {'OK' if abs(tot-chk['actual'][ix])<0.01 else 'DIFERENCIA'}",file=sys.stderr)
    c,tp,tu=chk['tarjeta']
    sp=sum(num(r[6]) for r in rows if r[0]==c and r[5]=='Pesos'); su=sum(num(r[6]) for r in rows if r[0]==c and r[5]=='Dolares')
    print(f"  tarjeta {c}: consumos $ {sp:,.2f} vs {tp:,.2f} | U$S {su:,.2f} vs {tu:,.2f}",file=sys.stderr)
    return rows
def amt(s):
    t=f"{num(s):,.2f}"
    return t[:-3] if t.endswith('.00') else t
out=sys.argv[1]; rows=[]
for p in sys.argv[2:]:
    rr=parse(p); rows+=rr; print(f"  {p}: {len(rr)} registros",file=sys.stderr)
lines=["Numero Tarjeta;Fecha Origen;Establecimiento;Numero Comprobante;Moneda;Importe"]
for c,f,e,q,n,m_,i in rows:
    lines.append(f"XXXX XXXX XXXX {c};{f};{e.ljust(33)}{q};{n.ljust(10)};{m_};{amt(i)}")
open(out,"w",encoding="utf-8").write("\n".join(lines)+"\n")
print(f"  total: {len(rows)} -> {out}",file=sys.stderr)
