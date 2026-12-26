# ff3-importer — Plan de implementación

Importador que lee los extractos de varias fuentes (bancos, tarjetas, billeteras), los normaliza, detecta duplicados y transferencias, los categoriza con las categorías existentes en Firefly III y los carga por API en la cuenta de cada usuario (dos usuarios con cuentas separadas en Firefly).

Reemplaza el flujo actual: PDF → CSV → Data Importer → correcciones a mano.

---

## 1. Objetivos y criterios de éxito

| Objetivo | Criterio de aceptación |
|---|---|
| Una sola entrada para todas las fuentes | Galicia xlsx, BNA CSV, Mercado Pago CSV, Payoneer CSV, Visa PDF (Galicia formato viejo y nuevo, Nación) y Mastercard MP PDF se importan con el mismo comando |
| Cero duplicados | Importar dos veces el mismo archivo no crea ningún movimiento nuevo |
| Transferencias una sola vez | El pago de tarjeta desde la caja de ahorro queda como **una** transferencia, aunque aparezca en los dos extractos |
| Llegan categorizadas | ≥ 90 % de los movimientos con categoría válida de Firefly; el resto queda marcado para revisar |
| Datos verificados | Un resumen de tarjeta que no cierra al centavo contra su total **no se carga** |
| Multiusuario | Cada fuente se carga en el usuario y la cuenta definidos en la configuración, con su propio token |

Fuera de alcance (por ahora): presupuestos, cotizaciones de inversiones, conexión automática a home banking.

---

## 2. Arquitectura

```
Front web (login por usuario, subida, revisión)        Carpeta vigilada (opcional, fase 5)
   │  API JSON (§15)                                          │
   ▼                                                          ▼
[0] Detección de dueño y cuenta (§14)  ◄──────────────────────┘
   │
   ▼
[1] Lectores (uno por formato)  ──►  Movimiento (modelo común)
   │
   ▼
[2] Normalización + controles  (reglas de cuotas, tarjeta 0000, USD, control de saldo)
   │
   ▼
[3] Dedup (external_id) + detección de transferencias
   │
   ▼
[4] Categorización (categorías leídas de FF3 + reglas.yaml)
   │
   ▼
[5] Plan de carga (dry-run)  ──►  revisión  ──►  POST /api/v1/transactions
```

**Stack sugerido:**
- **Backend:** Python 3.12, `FastAPI` (API JSON), `httpx`, `pydantic`, `pdfplumber` o `pdftotext` (poppler), `openpyxl`, `pyyaml`, `python-dotenv`, `typer` (CLI), `sqlite`, `pytest`.
- **Frontend:** React + TypeScript + Vite, cliente de API generado desde el OpenAPI del backend. Se compila a estáticos que sirve el mismo FastAPI.

**Despliegue:** un contenedor Docker en el homelab, en la misma red que Firefly III (FastAPI sirve la API y el front). Acceso por la red local o el túnel existente.

---

## 3. Estructura del repo

```
ff3-importer/
├── CLAUDE.md                  # contexto común (ver §12)
├── PLAN.md                    # este documento
├── docs/
│   └── api.md                 # contrato front ↔ back (§15); lo mantiene el agente de back
├── .env.example
├── config/
│   ├── cuentas.yaml           # usuario → cuentas FF3 + identificadores (§4, §14)
│   └── reglas.yaml            # comercio → categoría, por usuario
├── frontend/                  # territorio del agente de front (§16)
│   ├── CLAUDE.md
│   ├── src/                   # pantallas: login, subir, revisar, historial
│   └── src/api/               # cliente generado desde openapi.json
├── backend/src/ff3imp/        # territorio del agente de back (§16)
│   ├── api/                   # FastAPI: routers auth, uploads, plan, push, catalogos
│   ├── auth.py                # login, sesiones, usuario → token FF3
│   ├── deteccion.py           # dueño, cuenta y formato de cada archivo (§14)
│   ├── servicio.py            # orquesta: subir → detectar → leer → plan → push (lo usan API y CLI)
│   ├── cli.py                 # comandos: accounts, categories, plan, push, bootstrap-rules
│   ├── config.py
│   ├── modelo.py              # Movimiento, LotePorFuente
│   ├── lectores/
│   │   ├── base.py            # interfaz Lector
│   │   ├── visa_galicia_v1.py # formato viejo (hasta ~abr 2026) — basado en parse_visa.py
│   │   ├── visa_galicia_v2.py # formato nuevo (CONSOLIDADO / DETALLE DEL CONSUMO) — basado en parse_galicia.py
│   │   ├── visa_nacion.py     # basado en parse_visa.py
│   │   ├── mp_mastercard_pdf.py # basado en parse_mp.py
│   │   ├── galicia_xlsx.py
│   │   ├── bna_csv.py
│   │   ├── mp_csv.py
│   │   └── payoneer_csv.py
│   ├── normalizar.py          # reglas de negocio (§6)
│   ├── dedup.py               # external_id (§7)
│   ├── transferencias.py      # matching (§8)
│   ├── categorizar.py         # reglas → caché → Haiku (§9)
│   ├── clasificador_llm.py    # llamada a Haiku con salida estructurada (§9.1)
│   ├── cache.py               # SQLite: external_ids cargados + categorias_cache
│   └── ff3.py                 # cliente API (§10)
├── backend/tests/
│   ├── fixtures/              # extractos reales anonimizados + totales esperados
│   └── test_*.py
└── Dockerfile                 # multi-stage: build del front + backend
```

Los tres scripts actuales (`parse_visa.py`, `parse_galicia.py`, `parse_mp.py`) son la referencia de los lectores PDF: ya resuelven el formato y los controles de saldo.

---

## 4. Configuración

### `.env` (no se versiona)
```
FF3_URL=https://firefly.<dominio>
FF3_TOKEN_USUARIO1=...
FF3_TOKEN_USUARIO2=...
ANTHROPIC_API_KEY=...          # opcional: sin clave, lo no resuelto queda sin categoría
CATEGORIZER_MODEL=claude-haiku-5-5
WEB_SESSION_SECRET=...         # firma de la cookie de sesión
WEB_PASSWORD_USUARIO1=<hash bcrypt>
WEB_PASSWORD_USUARIO2=<hash bcrypt>
TZ=America/Argentina/Buenos_Aires
```

Los tokens de Firefly nunca llegan al navegador: el front solo tiene la cookie de sesión y el backend usa el token del usuario logueado.

### `config/cuentas.yaml`
```yaml
usuarios:
  usuario1:
    token_env: FF3_TOKEN_USUARIO1
    cuentas:
      galicia_ca:      { ff3_id: _, moneda: ARS, formato: galicia_xlsx, identificadores: [] }
      galicia_ca_usd:  { ff3_id: _, moneda: USD, formato: galicia_xlsx, identificadores: [] }
      visa_galicia:    { ff3_id: _, moneda: ARS, formato: [visa_galicia_v1, visa_galicia_v2], tarjetas: ["<ult4>"], identificadores: ["<nro-cuenta>"] }
      visa_nacion:     { ff3_id: _, moneda: ARS, formato: visa_nacion, tarjetas: ["<ult4>", "<ult4-adicional>"], identificadores: ["<nro-cuenta>"] }
      mp_mastercard:   { ff3_id: _, moneda: ARS, formato: mp_mastercard_pdf, tarjetas: ["<ult4>"], identificadores: ["<cuit>"] }
      mp_cuenta:       { ff3_id: _, moneda: ARS, formato: mp_csv, identificadores: [] }
      payoneer:        { ff3_id: _, moneda: USD, formato: payoneer_csv, identificadores: [] }
      fima:            { ff3_id: _, moneda: ARS, formato: null }   # solo como contraparte de transferencias
  usuario2:
    token_env: FF3_TOKEN_USUARIO2
    cuentas: {}   # completar
```

`ff3imp accounts --user usuario1` lista las cuentas de Firefly (`id`, nombre, tipo, moneda) para completar los `ff3_id`.

`identificadores`: números de cuenta, CUIT, CBU/alias o datos que aparecen en el archivo y permiten saber de quién es (§14). Los vacíos se completan cuando haya muestras de cada fuente.

### `config/reglas.yaml`
```yaml
usuario1:
  - match: "MERPAGO\\*AU(SOL|SA|OESTE|BASA)"   # regex sobre la descripción
    categoria: Movilidad
  - match: "^OSDE"
    categoria: Salud
  - match: "EDENOR|METROGAS|PERSONAL |IPLAN|ABL "
    categoria: Servicios
  - match: "IIBB PERCEP|IVA RG|DB\\.RG 5617|INTERESES FINANCIACION|DB IVA"
    categoria: Banco
usuario2: []
```

---

## 5. Modelo común

```python
class Movimiento(BaseModel):
    usuario: str              # usuario1 | usuario2
    cuenta: str               # clave de cuentas.yaml
    fuente: str               # formato del lector
    archivo: str              # nombre del archivo de origen
    fecha: date               # ya ajustada (regla de cuotas)
    fecha_original: date      # la que trae el extracto
    descripcion: str          # limpia (sin "USD 40,00", sin espacios dobles)
    importe: Decimal          # signo: negativo = sale de la cuenta, positivo = entra
    moneda: Literal["ARS", "USD"]
    importe_ext: Decimal | None = None   # para foreign_amount
    moneda_ext: str | None = None
    comprobante: str | None = None       # 7 dígitos con ceros a la izquierda
    cuota: str | None = None             # "05/12"
    tarjeta: str | None = None           # "1234", "0000" para pagos y cargos de cierre
    tipo: Literal["gasto", "ingreso", "transferencia"] = "gasto"
    contraparte: str | None = None       # cuenta destino en transferencias
    categoria: str | None = None
    external_id: str                     # §7
    flags: list[str] = []                # "sin_categoria", "posible_transferencia", ...
```

---

## 6. Reglas de normalización (ya validadas)

1. **Fecha de cuotas.** Si un movimiento tiene cuota y su fecha original es anterior al inicio del período (cierre anterior), se mantiene el día y se usa el **primer mes en que esa fecha cae dentro del período** (cierre anterior..cierre actual). Si el día no existe en el mes, se usa el último día. Las cuotas que ya caen dentro del período conservan su fecha.
2. **Tarjeta 0000.** Pagos, devoluciones (DEV.IMP.), transferencia de deuda, percepciones, IVA, intereses y cargos de cierre van con la tarjeta `0000`.
3. **Período.** Se toma del PDF: cierre anterior y cierre actual (Galicia v2: fila de fechas del encabezado; Galicia v1 / Nación: "CIERRE ANTERIOR"; MP: "Cierre anterior / Cierre actual", sin año → año del cierre, con override `--anio`).
4. **Control de saldo (bloqueante).** Saldo anterior + movimientos = saldo actual / total a pagar, por moneda, con tolerancia de 0,01. Si no cierra, el lote queda rechazado y no se carga nada.
5. **Movimientos que se compensan.** Cargos duplicados por el banco con su reverso en el mismo resumen (ej. OSDE ×2 y −1) se cargan tal cual; se compensan solos.
6. **USD en tarjetas.** Ver decisión pendiente D1 (§13).

---

## 7. Duplicados

- `external_id = sha1(usuario | cuenta | fecha_original | comprobante | importe | moneda | descripcion_normalizada | n)`, donde `n` desambigua movimientos idénticos en el mismo extracto (ej. dos AUSOL de 1.192,99 el mismo día con distinto comprobante; si no hay comprobante, `n` es el orden de aparición).
- Antes de cargar se consulta Firefly: `GET /api/v1/search/transactions?query=external_id:<id>` (o caché local, §10).
- En el POST se envía además `error_if_duplicate_hash: true`.
- Prefijos de importaciones anteriores ("2-…", "Cuota 03/03" vs "C.03/03"): la descripción normalizada los ignora.

---

## 8. Transferencias

**Dentro de un mismo usuario** → una sola transacción de tipo `transfer`.

Matching:
- mismo usuario;
- importes iguales y de signo opuesto (misma moneda, o equivalente si hay TC explícito);
- fechas a ≤ 4 días;
- par de cuentas conocido en `cuentas.yaml` (ej. `galicia_ca → visa_galicia`, `fima → visa_galicia`, `payoneer → galicia_ca_usd`), o descripción que matchea patrones (`PAGO TARJETA VISA`, `SU PAGO EN PESOS`, `Movimiento de cuentas Fima`).

Si solo aparece un lado (ej. se importa el resumen de la tarjeta pero todavía no el extracto del banco), se carga como transferencia igual, usando la contraparte configurada. Cuando llega el otro extracto, su lado se reconoce por `external_id` del par y no se carga.

**Entre los dos usuarios** → no puede ser una transferencia (son usuarios distintos). Se carga un gasto en uno y un ingreso en el otro, con el mismo `external_id` base y la etiqueta `entre-usuarios`.

---

## 9. Categorización

1. Al iniciar, `GET /api/v1/categories` por usuario → set de categorías válidas.
2. `reglas.yaml` se valida contra ese set: una regla que apunta a una categoría inexistente es un error de configuración y no se crea la categoría.
3. Orden: primera regla que matchea gana. Las transferencias no llevan categoría.
4. Sin match → `categoria=None` y flag `sin_categoria`.
5. `ff3imp bootstrap-rules --user usuario1 --desde 2026-01-01`: lee las transacciones ya categorizadas en Firefly, agrupa por comercio normalizado y propone reglas (comercio → categoría más frecuente, con % de coincidencia). Salida en un YAML para revisar a mano.
6. Si no hay regla, se busca el comercio en la **caché local de categorías**. Si tampoco está, se consulta al **clasificador con Haiku** (§9.1) y la respuesta se guarda en la caché.

### 9.1 Clasificador con Haiku

Orden de resolución de la categoría:

```
reglas.yaml  →  caché local  →  Haiku  →  (sin categoría)
                     ▲             │
                     └─ guarda ────┘
```

- **Una sola llamada por lote**, no un agente con herramientas: el importer junta todos los comercios sin resolver de la corrida y los manda juntos. Modelo `claude-haiku-5-5` (configurable en `.env`).
- **Salida estructurada** (JSON schema): por cada comercio, `categoria` (enum con las categorías de ese usuario leídas de FF3, más `"sin_categoria"`) y `confianza` (`alta` | `baja`). No puede inventar categorías.
- **Contexto**: la lista de categorías del usuario y hasta ~30 ejemplos de su historial (comercio normalizado → categoría), tomados de la caché confirmada.
- **Datos enviados**: solo descripción normalizada, importe y fecha. Nunca números de cuenta, tarjeta ni CUIT. Cada usuario con sus propias categorías y ejemplos.
- **Si la API falla** o no hay `ANTHROPIC_API_KEY`: los movimientos quedan sin categoría y la importación sigue. Nunca bloquea.

**Caché local** (tabla SQLite `categorias_cache`, por usuario):

| Campo | Uso |
|---|---|
| `usuario`, `comercio_norm` | clave (comercio normalizado: sin números de sucursal, comprobantes ni espacios dobles; ej. `DISCO SM 977` → `DISCO SM`) |
| `categoria` | categoría de FF3 o `sin_categoria` |
| `origen` | `haiku` \| `confirmada` \| `bootstrap` |
| `confianza` | `alta` \| `baja` |
| `actualizado` | fecha |

Comportamiento:
- **Haiku con confianza alta** → se aplica la categoría y se guarda con `origen=haiku`. La próxima vez que aparezca ese comercio se resuelve desde la caché, sin llamar a la API.
- **Haiku con confianza baja o `sin_categoria`** → el movimiento se carga sin categoría, con flag `sin_categoria`, y se guarda en caché igual para no volver a preguntar en cada corrida. Se vuelve a consultar solo con `--recategorizar`.
- **Revisión**: lo que el usuario confirma o corrige pasa a `origen=confirmada` (y con `ff3imp rules export` se puede volcar a `reglas.yaml`). Una entrada confirmada nunca la pisa Haiku.
- `bootstrap-rules` también llena la caché con `origen=bootstrap` a partir del historial de FF3.

---

## 10. Cliente Firefly III

| Uso | Endpoint |
|---|---|
| Cuentas | `GET /api/v1/accounts?type=asset` (y `liability` si las tarjetas son pasivos) |
| Categorías | `GET /api/v1/categories` |
| Crear | `POST /api/v1/transactions` con `apply_rules: true`, `error_if_duplicate_hash: true` |
| Buscar | `GET /api/v1/search/transactions?query=...` |
| Lectura masiva | `GET /api/v1/transactions?start=&end=` (para bootstrap y dedup) |

Cuerpo de ejemplo de un gasto:
```json
{
  "error_if_duplicate_hash": true,
  "apply_rules": true,
  "transactions": [{
    "type": "withdrawal",
    "date": "2026-11-25",
    "amount": "480984.00",
    "description": "OSDE 000000000000000",
    "source_id": "<ff3_id visa_galicia>",
    "destination_name": "OSDE",
    "category_name": "Salud",
    "external_id": "a1b2c3...",
    "tags": ["ff3imp", "ff3imp:2026-12-26T14-05-lote-001"],
    "notes": "Fuente: galicia-resumen_cuenta_visa_Dic_2026.pdf | comprobante 0000001"
  }]
}
```

- Un `httpx.Client` por usuario, con su token. Reintentos con backoff ante 5xx y 429.
- Caché local (SQLite) de los `external_id` ya cargados, para no consultar Firefly por cada movimiento.

### 10.1 Tags y rollback

Se trabaja contra el **Firefly de producción**, con el usuario real. Para que cualquier carga se pueda auditar y deshacer:

- Cada carga (`push` por CLI o "Cargar en Firefly" en el front) genera un `lote_id` (fecha-hora + secuencia, ej. `2026-12-26T14-05-lote-001`).
- Toda transacción creada lleva los tags **`ff3imp`** y **`ff3imp:<lote_id>`**, y en `notes` el archivo de origen y el lote.
- El lote queda registrado en SQLite: usuario, archivo, fecha, cantidad, IDs de Firefly creados.
- `ff3imp rollback --lote <lote_id> --user <usuario>`: borra en Firefly las transacciones de ese lote (por ID registrado, verificando que tengan el tag del lote) y marca el lote como revertido. Pide confirmación salvo `--yes`. Requiere el OK del dueño.
- En el front, el historial muestra el `lote_id` de cada carga.
- Antes de la primera carga real: backup de la base de Firefly.

---

## 11. Fases

Hay dos líneas de trabajo en paralelo (§16). El back arranca primero; el front arranca cuando el contrato de la API (§15) está escrito y el back sirve respuestas de ejemplo.

| Fase | Back | Front |
|---|---|---|
| 0 | Base, cliente FF3, `accounts`, `categories` | — |
| 1 | Lectores PDF, normalización, dedup, CLI `plan`/`push` | Proyecto Vite, login y layout contra mocks |
| 2 | Bancos/billeteras, transferencias, detección de dueño (§14) | Pantalla de subida con resultado de detección |
| 3 | API completa (§15), categorías + Haiku | Revisión, corrección de categorías, carga, historial |
| 4 | Segundo usuario: cuentas, reglas, entre-usuarios | Ajustes de multiusuario |
| 5 | Docker, carpeta vigilada, notificaciones | Build integrado en el contenedor |

### Fase 0 — Base (1–2 sesiones)
- Repo, `pyproject`, `.env.example`, `config/`, cliente FF3.
- Comandos `accounts` y `categories` para los dos usuarios.
- Primera versión de `docs/api.md` (§15) para que el front pueda empezar.
- **Listo cuando:** `ff3imp accounts --user usuario1` lista las cuentas con su ID y `cuentas.yaml` queda completo.

### Fase 1 — Tarjetas PDF + carga (reemplaza el flujo actual)
- Lectores `visa_galicia_v1`, `visa_galicia_v2`, `visa_nacion`, `mp_mastercard_pdf` a partir de los tres scripts.
- Normalización (§6), dedup (§7), `plan` (dry-run) y `push`.
- Tests con los PDFs de 2026 que ya tenemos: totales esperados por resumen.
- **Listo cuando:** se cargan los resúmenes desde la fecha de corte, re-importar no crea nada y el saldo de cada tarjeta en Firefly coincide con el último resumen.

### Fase 2 — Bancos y billeteras + transferencias
- Lectores `galicia_xlsx`, `bna_csv`, `mp_csv` (con su limpieza), `payoneer_csv`. Primero se dejan muestras reales anonimizadas en `tests/fixtures/`.
- Matching de transferencias (§8).
- Detección de dueño, cuenta y formato (§14).
- Front: pantalla de subida que muestra lo detectado y permite elegir la cuenta cuando no hay identificadores.
- **Listo cuando:** un mes completo con caja de ahorro + tarjetas se carga sin ninguna transferencia duplicada, y cada archivo de muestra se asigna solo a la cuenta correcta.

### Fase 3 — API, front de revisión y categorías
- Back: todos los endpoints de §15; `bootstrap-rules`, validación de `reglas.yaml`, caché de categorías y clasificador con Haiku (§9.1), con tests que mockean la API.
- Front: pantallas de revisión, corrección de categorías, carga a Firefly e historial (§15.2). Desde acá el front es el modo normal de uso; la CLI queda para tareas de mantenimiento.
- **Listo cuando:** un mes completo se sube, revisa y carga desde el navegador, y ≥ 90 % de los movimientos llegan con categoría.

### Fase 4 — Segundo usuario
- Su usuario web, su token, sus fuentes e identificadores en `cuentas.yaml`, sus reglas.
- Movimientos entre usuarios (§8).
- **Listo cuando:** el segundo usuario carga un mes completo desde el front sin tocar Firefly a mano.

### Fase 5 — Operación
- Dockerfile multi-stage y despliegue en el homelab.
- Opcional: carpeta vigilada (los archivos que aparecen se procesan con detección automática y quedan en el historial para revisar).
- Resumen de cada carga (mail o notificación).

---

## 12. `CLAUDE.md` sugeridos

### Raíz (`CLAUDE.md`, lo leen los dos agentes)
```
# ff3-importer
- Plan completo en PLAN.md. Contrato front ↔ back en docs/api.md.
- Dos agentes: back trabaja solo en backend/ y docs/api.md; front trabaja solo en frontend/.
- Un cambio de contrato lo propone el back en docs/api.md (con versión y changelog) antes de implementarlo.
- Los tokens de Firefly y la API key de Anthropic nunca salen del backend.
```

### `backend/CLAUDE.md`
```
- Python 3.12. Correr tests con `pytest`. Formato con `ruff format`.
- Nunca hacer POST a Firefly ni llamar a la API de Anthropic en tests: usar transporte mock.
- Haiku solo categoriza lo que no resolvieron reglas.yaml ni la caché; nunca crea categorías ni pisa una entrada confirmada.
- `push` siempre corre primero el plan y pide confirmación salvo `--yes`.
- Importes con Decimal, nunca float. Fechas sin hora, zona America/Argentina/Buenos_Aires.
- Un lote cuyo control de saldo no cierra al centavo se rechaza entero.
- Las reglas de normalización están en PLAN.md §6: no cambiarlas sin preguntar.
- Fixtures en tests/fixtures: datos reales anonimizados (sin nombre, CUIT, ni número de tarjeta completo).
- La lógica vive en servicio.py; los routers de la API y la CLI solo la llaman.
- Cada endpoint de docs/api.md tiene test. El OpenAPI (/openapi.json) tiene que coincidir con docs/api.md.
- Un usuario nunca puede ver ni cargar subidas de otro usuario.
```

### `frontend/CLAUDE.md`
```
- React + TypeScript + Vite. Cliente de API generado desde /openapi.json del backend (no escribir fetch a mano).
- Mientras el endpoint no exista, usar mocks con la forma exacta de docs/api.md.
- No guardar tokens ni datos financieros en localStorage; la sesión es la cookie del backend.
- Importes: mostrar con formato es-AR (1.234,56) y la moneda; los negativos en rojo.
- Pantallas simples y sobrias; tablas legibles en notebook.
```

---

## 13. Decisiones pendientes

| # | Tema | Opciones | Sugerencia |
|---|---|---|---|
| D1 | Consumos en USD en tarjetas en pesos | (a) gasto en ARS + `foreign_amount` USD, con el TC de la "TRANSFERENCIA DEUDA" del resumen siguiente, sin cargar la línea en pesos de esa transferencia; (b) como hoy (USD como pesos, warning) + cargar la transferencia de deuda en pesos | (a): el banco da el TC exacto. Si se pagan en USD desde la caja en dólares, es una transferencia con importe en moneda extranjera |
| D2 | Fecha de corte | Reimportar historia vs arrancar con saldos verificados | Arrancar el 01/12/2026 (o el próximo cierre) con los saldos que ya cuadramos |
| D3 | Revisión antes de cargar | — | **Decidido:** front web (§15); la terminal solo en fases 1–2 |
| D4 | Entrada de archivos | — | **Decidido:** subida por el front; carpeta vigilada opcional en fase 5 |
| D5 | Fuentes del segundo usuario | — | Relevar antes de la fase 4 |
| D6 | Tarjetas como activo o pasivo en FF3 | Hoy son cuentas de activo | Mantener: cambiarlo implica migrar saldos |
| D7 | Recuperar contraseña / alta de usuarios | Manual en `.env` / pantalla de administración | Manual en `.env`: son dos usuarios |

---

## 14. Detección de dueño, cuenta y formato

Cada archivo subido pasa por `deteccion.py` antes de leerse:

1. **Formato.** Por extensión y firma de contenido (ej. Galicia v2: "CONSOLIDADO" + "DETALLE DEL CONSUMO"; Galicia v1 / Nación: "CIERRE ANTERIOR" + "Tarjeta NNNN Total Consumos"; MP PDF: "Este es tu resumen de" + "Con tarjeta virtual"; xlsx/CSV: nombres de columnas).
2. **Identificadores.** Se buscan en el texto los `identificadores` y `tarjetas` de todas las cuentas de todos los usuarios en `cuentas.yaml` (número de cuenta, últimos 4 de la tarjeta, CUIT, CBU/alias).
3. **Resultado:**

| Caso | Qué pasa |
|---|---|
| Coincide con una sola cuenta del usuario logueado | Se asigna sola. |
| Coincide con una cuenta de **otro** usuario | Se rechaza: "Este archivo es de la cuenta X del otro usuario". No se carga en la cuenta equivocada. |
| No hay identificadores (algunos CSV) | El usuario elige la cuenta entre las suyas que aceptan ese formato. |
| El usuario elige una cuenta que contradice lo detectado | Se rechaza con el motivo. |
| Formato desconocido | Se rechaza: "Formato no reconocido" (y se guarda el archivo para armar el lector). |

4. **Archivo ya procesado** (mismo hash SHA-256): se avisa y se muestra la carga anterior; si se sigue igual, la dedup (§7) evita duplicar movimientos.

---

## 15. API y front

### 15.1 Contrato (`docs/api.md`)

Todas las rutas bajo `/api`, JSON, sesión por cookie `HttpOnly`. Errores con forma única: `{ "error": { "codigo": "...", "mensaje": "...", "detalle": {...} } }`.

| Método | Ruta | Uso |
|---|---|---|
| POST | `/api/auth/login` | `{usuario, password}` → cookie de sesión |
| POST | `/api/auth/logout` | cierra la sesión |
| GET | `/api/me` | usuario logueado |
| GET | `/api/cuentas` | cuentas del usuario (nombre, moneda, formatos aceptados) |
| GET | `/api/categorias` | categorías del usuario, leídas de FF3 |
| POST | `/api/subidas` | multipart con uno o más archivos → por archivo: `id`, `formato`, `cuenta` detectada o `null`, `periodo`, `estado` |
| POST | `/api/subidas/{id}/cuenta` | asigna la cuenta cuando no se detectó |
| GET | `/api/subidas/{id}/plan` | control de saldo, resumen (nuevos, duplicados, transferencias, sin categoría) y lista de movimientos |
| PATCH | `/api/subidas/{id}/movimientos/{mid}` | cambia categoría, excluye o marca como transferencia |
| POST | `/api/subidas/{id}/cargar` | carga en Firefly → cargados, salteados, errores |
| GET | `/api/subidas` | historial del usuario (archivo, fecha, cuenta, estado, totales) |
| DELETE | `/api/subidas/{id}` | descarta una subida no cargada |

Estados de una subida: `detectando → requiere_cuenta → listo_para_revisar → cargando → cargado`, o `rechazado` (con motivo).

Movimiento en el plan:
```json
{
  "id": "m_0123",
  "fecha": "2026-11-25",
  "descripcion": "OSDE 000000000000000",
  "importe": "-480984.00",
  "moneda": "ARS",
  "cuota": null,
  "tipo": "gasto",
  "contraparte": null,
  "categoria": "Salud",
  "categoria_origen": "regla",
  "estado": "nuevo",
  "flags": []
}
```
`categoria_origen`: `regla | cache | haiku | manual | null`. `estado`: `nuevo | duplicado | excluido`.

### 15.2 Pantallas

1. **Login.** Usuario y contraseña.
2. **Subir.** Arrastrar uno o varios archivos. Por cada uno: formato, cuenta y período detectados, y si el control de saldo cierra. Si falta la cuenta, un desplegable con las cuentas del usuario. Si se rechaza, el motivo.
3. **Revisar.** Resumen arriba (nuevos / duplicados / transferencias / sin categoría, totales por moneda). Tabla de movimientos con filtros por estado y por "sin categoría"; desplegable de categoría por fila (con indicación de dónde salió: regla, caché, Haiku); excluir fila. Las correcciones se guardan como `confirmada` en la caché (§9.1).
4. **Cargar.** Botón "Cargar en Firefly" con confirmación y resultado (cargados, salteados, errores).
5. **Historial.** Subidas del usuario con su estado; entrar a una cargada muestra qué se cargó.

---

## 16. Trabajo con dos agentes (front y back)

- **Territorios.** El agente de back solo toca `backend/`, `config/` y `docs/api.md`. El de front solo toca `frontend/`. Así pueden trabajar en paralelo sin conflictos (por ejemplo, en dos worktrees o ramas).
- **El contrato manda.** `docs/api.md` lo escribe el back en la fase 0 y lo versiona (`v0.1`, `v0.2`…) con un changelog. El front trabaja contra mocks con esa forma exacta hasta que el endpoint existe, y después regenera el cliente desde `/openapi.json`.
- **Orden.**
  1. Back: fase 0 + primera versión del contrato.
  2. Front: arranca con login y layout contra mocks mientras el back hace la fase 1.
  3. Back implementa endpoints en el orden de las pantallas (auth → subidas → plan → cargar → historial); el front conecta cada pantalla cuando su endpoint está listo.
- **Cambios de contrato.** Si el front necesita algo que no está, lo pide (nota en `docs/api.md` → sección "Pendientes"). El back decide y actualiza el contrato antes de implementarlo.
- **Integración.** Al final de cada fase: build del front servido por FastAPI y prueba de punta a punta con un resumen real (subir → revisar → cargar en un Firefly de prueba).
- **Firefly de producción.** Se desarrolla contra el Firefly real con el usuario real. Los agentes leen y usan `plan`; para escribir (`push`, `cargar`, `rollback`) necesitan el OK explícito del dueño en cada carga, y cada una queda etiquetada con su lote (§10.1) para poder deshacerla.
