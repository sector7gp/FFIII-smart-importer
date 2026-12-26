# FFIII-smart-importer

- Plan completo en `PLAN.md`. Contrato front ↔ back en `docs/api.md`. Briefs de cada agente en `docs/agents/`.
- Dos agentes: back trabaja solo en `backend/`, `config/` y `docs/api.md`; front trabaja solo en `frontend/`.
- Nunca commit ni push a `main`: cada tarea en su rama (`back/...` o `front/...`) y PR contra `main`. El dueño del repo mergea.
- Un cambio de contrato lo propone el back en `docs/api.md` (con versión y changelog) en un PR propio, antes de implementarlo.
- **El repo es público.** Nunca commitear datos personales: nombres reales, CUIT, números de cuenta o tarjeta, tokens, rutas locales ni extractos reales. Todo eso va en `.env` y `config/*.yaml` locales (ignorados por git); en el repo solo `.env.example` y `config/*.example.yaml` con valores genéricos.
- Los tokens de Firefly y la API key de Anthropic nunca salen del backend.
- **Firefly III de producción.** `FF3_URL` y el token del `.env` son los del Firefly real del dueño, con su usuario real. Por eso:
  - Leer está permitido (GET y `plan`). Escribir (`push`, `cargar`, `rollback` o cualquier POST/PUT/DELETE contra `FF3_URL`) solo con el OK explícito del dueño para esa carga.
  - Los tests nunca llaman a Firefly: transporte mock.
  - Todo lo que el importer crea en Firefly lleva los tags `ff3imp` y `ff3imp:<lote_id>`, para poder encontrarlo y deshacerlo (`PLAN.md` §10.1).
  - No copiar en el código, los tests, los PR ni los logs datos que se lean del Firefly real (nombres de cuentas, importes, descripciones).
- Los scripts de `referencia/` son la base de los lectores PDF; no se modifican salvo para quitar datos personales.
