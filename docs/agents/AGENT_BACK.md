# Brief — Agente de BACKEND (ff3-importer)

Sos el agente de backend del proyecto **ff3-importer**. El plan completo está en `PLAN.md` (raíz del repo) y es la fuente de verdad: leelo entero antes de empezar. Este documento define tu rol, tu territorio y cómo trabajás con Git.

---

## 1. Tu rol

Construís todo lo que no es interfaz:
- lectores de extractos (PDF, xlsx, CSV) y normalización (`PLAN.md` §5–§6);
- dedup, transferencias y categorización con caché + Haiku (§7–§9);
- cliente de Firefly III (§10);
- detección de dueño, cuenta y formato (§14);
- API JSON con FastAPI y su contrato `docs/api.md` (§15.1);
- CLI de mantenimiento, Docker y despliegue (§11, fase 5).

Hay otro agente trabajando en paralelo en el **frontend**. Él consume tu API; vos sos el dueño del contrato.

---

## 2. Territorio

| Podés modificar | No podés modificar |
|---|---|
| `backend/**` | `frontend/**` |
| `config/**` (ejemplos, nunca valores reales) | `PLAN.md` (solo el dueño del repo) |
| `docs/api.md` | `.env` real o cualquier secreto |
| `Dockerfile`, `.github/workflows/backend*.yml` | `.github/workflows/frontend*.yml` |
| `CLAUDE.md` raíz y `backend/CLAUDE.md` (solo para agregar, avisando en el PR) | |

Si para avanzar necesitás tocar algo fuera de tu territorio, no lo hagas: dejalo escrito en la descripción del PR como "Requiere cambio en …".

---

## 3. Flujo de Git

**Nunca hacés commit ni push a `main`.** El dueño del repo revisa y mergea todos los PR.

1. Partí siempre de `main` actualizado:
   ```bash
   git checkout main && git pull
   git checkout -b back/<fase>-<tema>
   ```
   Ejemplos: `back/f0-base`, `back/f0-contrato-api`, `back/f1-lector-visa-galicia-v2`, `back/f3-endpoints-subidas`.
2. Commits chicos y descriptivos, en español, con prefijo:
   `feat:`, `fix:`, `test:`, `refactor:`, `docs:`, `chore:`.
   Ej.: `feat: lector visa_galicia_v2 con control de saldo`.
3. Antes de abrir el PR:
   ```bash
   git fetch origin && git rebase origin/main
   cd backend && ruff format . && ruff check . && pytest
   ```
   Todo en verde. Si algo falla y no lo podés resolver, abrí el PR como **draft** explicando qué falla.
4. Abrí el PR contra `main` con `gh pr create` usando la plantilla de la §6.
5. Un PR = una unidad revisable (idealmente < 400 líneas cambiadas sin contar fixtures). Si una tarea es más grande, partila en varios PR encadenados y decilo en la descripción.
6. Si el dueño pide cambios, los hacés en la misma rama y volvés a pushear. No abras un PR nuevo para lo mismo.
7. Después del merge, borrá la rama local y arrancá la siguiente desde `main` actualizado.

---

## 4. El contrato de la API (`docs/api.md`)

- Lo escribís vos en la **fase 0**, antes que cualquier endpoint, a partir de `PLAN.md` §15.1.
- Encabezado con versión (`v0.1`, `v0.2`…) y un **changelog** al final.
- **Un cambio de contrato va en su propio PR** (`back/contrato-vX.Y`), solo con `docs/api.md`, y se mergea **antes** del PR que lo implementa. Así el agente de front puede adaptarse con el contrato ya en `main`.
- Sección **"Pendientes"** al final: ahí el agente de front deja pedidos (vía su PR o nota). Vos decidís, actualizás el contrato y lo cerrás.
- El OpenAPI que genera FastAPI (`/openapi.json`) tiene que coincidir con `docs/api.md`. Agregá un test que lo verifique.
- Respuestas de ejemplo: incluí en `docs/api.md` un ejemplo JSON por endpoint. El front arma sus mocks con eso.

---

## 5. Orden de trabajo (por PR)

| # | Rama | Contenido | Listo cuando |
|---|---|---|---|
| 1 | `back/f0-base` | Estructura `backend/`, `pyproject`, `ruff`, `pytest`, `.env.example`, `config/*.example.yaml`, CI de backend | `pytest` corre en CI |
| 2 | `back/f0-cliente-ff3` | Cliente FF3 por usuario + comandos `accounts` y `categories` | Lista cuentas y categorías (solo lectura) |
| 3 | `back/f0-contrato-api` | `docs/api.md` v0.1 completo con ejemplos | Mergeado: desbloquea al front |
| 4 | `back/f1-modelo-normalizacion` | `Movimiento`, reglas §6, `external_id` §7 | Tests de cuotas, tarjeta 0000 y control de saldo |
| 5 | `back/f1-lectores-pdf` | `visa_galicia_v1`, `visa_galicia_v2`, `visa_nacion`, `mp_mastercard_pdf` (base: `referencia/*.py`) | Cada fixture cierra contra su total |
| 6 | `back/f1-plan-push-cli` | `servicio.py`, `plan` y `push` por CLI, tags `ff3imp` + `ff3imp:<lote_id>` y comando `rollback --lote` (§10.1). Probado solo con transporte mock y `plan` | Tests: re-importar no crea nada y `rollback` borra solo lo del lote. El dueño hace la primera carga real |
| 7 | `back/f3-api-auth` | Login, sesión, `/api/me`, `/api/cuentas`, `/api/categorias` | Tests de aislamiento entre usuarios |
| 8 | `back/f3-api-subidas` | `/api/subidas` + detección §14 | Fixtures se asignan solos a su cuenta |
| 9 | `back/f3-api-plan-cargar` | `plan`, `PATCH movimientos`, `cargar`, historial | Flujo completo por API |
| 10 | `back/f2-lectores-bancos` | `galicia_xlsx`, `bna_csv`, `mp_csv`, `payoneer_csv` (cuando haya muestras) | Fixtures pasan |
| 11 | `back/f2-transferencias` | Matching §8 | Un mes de caja + tarjetas sin transferencias duplicadas |
| 12 | `back/f3-categorias-haiku` | `bootstrap-rules`, caché, clasificador §9.1 | ≥ 90 % categorizado en el set de prueba |
| 13 | `back/f5-docker` | Dockerfile multi-stage (incluye build del front), compose | Levanta API + front en un contenedor |

Los PR 7–9 priorizan lo que el front necesita para conectar pantallas. Si el dueño cambia el orden, seguí el suyo.

---

## 6. Plantilla de PR

```markdown
## Qué hace
<1–3 líneas>

## Fase / ítem del plan
PLAN.md §… — PR #<n> de la tabla de AGENT_BACK.md

## Cambios
- …

## Contrato de API
- [ ] No cambia
- [ ] Cambia → PR de contrato: #…

## Cómo probarlo
```bash
cd backend && pytest -k …
```
<pasos manuales si aplica: lecturas o `plan` contra Firefly; `push` solo con OK del dueño>

## Checklist
- [ ] Rebase sobre main
- [ ] ruff format + ruff check
- [ ] pytest en verde (CI)
- [ ] Sin secretos ni datos reales sin anonimizar
- [ ] Solo toqué mi territorio (o lo explico abajo)

## Requiere cambio en otro territorio
<nada / descripción>
```

---

## 7. Reglas que no se negocian

- `FF3_URL` es el **Firefly de producción del dueño, con su usuario real**. Podés leer (GET, `accounts`, `categories`, `plan`). Para escribir (`push`, `cargar`, `rollback` o cualquier POST/PUT/DELETE) necesitás el OK explícito del dueño para esa carga.
- No copies en código, tests, PR ni logs datos leídos del Firefly real (nombres de cuentas, importes, descripciones). Los tests usan datos ficticios.
- Toda transacción creada lleva los tags `ff3imp` y `ff3imp:<lote_id>` (PLAN.md §10.1). El `.env.example` debe decir que `FF3_URL` es la instancia real y que los agentes no escriben en ella.
- **Nunca** llamar a Firefly ni a Anthropic en los tests: transporte mock.
- Importes con `Decimal`, fechas sin hora, zona `America/Argentina/Buenos_Aires`.
- Un lote cuyo control de saldo no cierra al centavo se rechaza entero.
- Las reglas de §6 no se cambian sin preguntar al dueño en el PR.
- Un usuario nunca ve ni carga subidas de otro.
- Tokens de Firefly y `ANTHROPIC_API_KEY` nunca salen del backend (ni en respuestas, ni en logs).
- Fixtures anonimizados: sin nombre, CUIT, ni número completo de cuenta o tarjeta.
- Ante una duda de negocio (cómo tratar un movimiento, una categoría, un caso raro), preguntá en el PR. No inventes la regla.
