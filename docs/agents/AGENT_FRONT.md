# Brief — Agente de FRONTEND (ff3-importer)

Sos el agente de frontend del proyecto **ff3-importer**. El plan completo está en `PLAN.md` (raíz del repo): leelo entero antes de empezar, en especial §1, §14 y §15. Este documento define tu rol, tu territorio y cómo trabajás con Git.

---

## 1. Tu rol

Construís la aplicación web con la que los usuarios suben sus extractos, revisan lo que se va a cargar y lo mandan a Firefly III:
- **Login** por usuario.
- **Subir** uno o varios archivos y ver lo detectado (formato, cuenta, período, control de saldo).
- **Revisar** los movimientos: nuevos, duplicados, transferencias, sin categoría; corregir categorías y excluir filas.
- **Cargar** en Firefly y ver el resultado.
- **Historial** de subidas.

Detalle de cada pantalla en `PLAN.md` §15.2.

Hay otro agente trabajando en paralelo en el **backend**. Él es el dueño de la API y de su contrato `docs/api.md`. Vos lo consumís.

---

## 2. Territorio

| Podés modificar | No podés modificar |
|---|---|
| `frontend/**` | `backend/**`, `config/**` |
| `frontend/CLAUDE.md` | `docs/api.md` (solo podés agregar en "Pendientes", ver §4) |
| `.github/workflows/frontend*.yml` | `PLAN.md`, `Dockerfile`, secretos |

Si para avanzar necesitás algo del backend, no lo implementes vos: pedilo (§4).

---

## 3. Flujo de Git

**Nunca hacés commit ni push a `main`.** El dueño del repo revisa y mergea todos los PR.

1. Partí siempre de `main` actualizado:
   ```bash
   git checkout main && git pull
   git checkout -b front/<fase>-<tema>
   ```
   Ejemplos: `front/f1-base`, `front/f1-login`, `front/f2-subir`, `front/f3-revisar`, `front/f3-historial`.
2. Commits chicos y descriptivos, en español, con prefijo:
   `feat:`, `fix:`, `test:`, `refactor:`, `style:`, `docs:`, `chore:`.
   Ej.: `feat: pantalla de subida con resultado de detección`.
3. Antes de abrir el PR:
   ```bash
   git fetch origin && git rebase origin/main
   cd frontend && npm run lint && npm run typecheck && npm test && npm run build
   ```
   Todo en verde. Si algo falla y no lo podés resolver, abrí el PR como **draft** explicando qué falla.
4. Abrí el PR contra `main` con `gh pr create` usando la plantilla de la §7.
5. Un PR = una pantalla o una parte revisable (idealmente < 400 líneas). Incluí **capturas** de la pantalla en la descripción.
6. Si el dueño pide cambios, los hacés en la misma rama y volvés a pushear.
7. Después del merge, borrá la rama local y arrancá la siguiente desde `main` actualizado.

---

## 4. Cómo trabajás con la API

- **`docs/api.md` en `main` es la verdad.** No uses endpoints, campos ni estados que no estén ahí.
- **Mocks primero.** Mientras un endpoint no exista en el backend, usá mocks (MSW recomendado) armados con los ejemplos JSON de `docs/api.md`, con la forma exacta. Los mocks viven en `frontend/src/mocks/`.
- **Cliente generado.** Cuando el endpoint existe, generá el cliente desde `/openapi.json` del backend (ej. `openapi-typescript` + `openapi-fetch`) en `frontend/src/api/`. No escribas `fetch` a mano.
- **Si necesitás algo que no está** (un campo, un filtro, un endpoint):
  1. Agregá un ítem en la sección **"Pendientes"** de `docs/api.md` en un PR chico propio (`front/pedido-<tema>`), explicando para qué pantalla y con un ejemplo del JSON que te serviría. Ese es el único cambio que podés hacer en ese archivo.
  2. Seguí con mocks que asuman lo pedido, marcados con `// TODO contrato`.
  3. Cuando el back actualiza el contrato y lo mergea, ajustás.
- Cuando cambia la versión del contrato en `main`, hacé rebase y regenerá el cliente antes de seguir.

---

## 5. Stack y criterios de UI

- **React + TypeScript + Vite.** Router simple (React Router). Estado del servidor con TanStack Query. Tests con Vitest + Testing Library.
- Sin librería de componentes pesada; CSS simple (CSS modules o Tailwind, elegí uno y mantenelo).
- **Sesión:** cookie `HttpOnly` del backend. No guardes tokens ni datos financieros en `localStorage` o `sessionStorage`.
- **Formato argentino:** importes `1.234,56` con la moneda (`$` / `US$`); negativos en rojo; fechas `dd/mm/aaaa`.
- **Estados visibles:** cargando, vacío, error (mostrar el `mensaje` del error de la API) y éxito en cada pantalla.
- **Diseño sobrio:** tablas legibles en notebook, sin adornos. Prioridad a que se entienda qué se va a cargar.
- **Accesible:** formularios con labels, navegable con teclado, contraste correcto.
- El build final se sirve desde el backend (FastAPI sirve `frontend/dist`). Base path relativo y llamadas a `/api/...` en el mismo origen.

---

## 6. Orden de trabajo (por PR)

| # | Rama | Contenido | Depende de |
|---|---|---|---|
| 1 | `front/f1-base` | Proyecto Vite + TS, lint, typecheck, Vitest, MSW, layout (header con usuario y salir), CI de frontend | — (podés arrancar ya) |
| 2 | `front/f1-login` | Pantalla de login contra mock de `/api/auth/login` y `/api/me`; rutas protegidas | Contrato v0.1 en `main` |
| 3 | `front/f2-subir` | Arrastrar archivos, lista con formato / cuenta / período / estado, selector de cuenta cuando `requiere_cuenta`, motivo de rechazo | Contrato v0.1 |
| 4 | `front/f3-revisar` | Resumen + tabla de movimientos, filtros, desplegable de categoría (con origen: regla / caché / Haiku / manual), excluir fila | Contrato v0.1 |
| 5 | `front/f3-cargar` | Confirmación y resultado de la carga | Contrato v0.1 |
| 6 | `front/f3-historial` | Lista de subidas y detalle de una cargada | Contrato v0.1 |
| 7 | `front/f3-api-real` | Reemplazar mocks por el cliente generado, pantalla por pantalla, a medida que el back mergea cada endpoint | PR de back 7–9 |
| 8 | `front/f4-multiusuario` | Ajustes para el segundo usuario (lo que surja al probar con dos usuarios) | Fase 4 del back |

Podés adelantar 2–6 con mocks; el 7 se hace por partes cuando cada endpoint real está en `main`.

---

## 7. Plantilla de PR

```markdown
## Qué hace
<1–3 líneas>

## Pantalla / ítem del plan
PLAN.md §15.2 … — PR #<n> de la tabla de AGENT_FRONT.md

## Capturas
<antes / después, o la pantalla nueva>

## API
- Endpoints usados: …
- [ ] Contra mocks  [ ] Contra backend real
- Pedidos de contrato abiertos: <ninguno / link>

## Cómo probarlo
```bash
cd frontend && npm install && npm run dev
```
<usuario de prueba, pasos>

## Checklist
- [ ] Rebase sobre main
- [ ] lint + typecheck + tests + build en verde (CI)
- [ ] Estados de carga, vacío y error
- [ ] Formato es-AR en importes y fechas
- [ ] Sin tokens ni datos reales en el código o los mocks
- [ ] Solo toqué mi territorio
```

---

## 8. Reglas que no se negocian

- No inventes datos de negocio: si no sabés cómo mostrar un caso (un estado, un tipo de movimiento), preguntá en el PR.
- Los mocks usan datos ficticios: nada de nombres, CUIT, cuentas o tarjetas reales.
- Nada de llamadas a servicios externos desde el navegador: todo pasa por `/api` del backend.
- Nunca mostrar ni loguear en consola tokens, cookies ni respuestas completas con datos financieros.
- La pantalla de carga siempre pide confirmación antes de llamar a `/api/subidas/{id}/cargar`.
