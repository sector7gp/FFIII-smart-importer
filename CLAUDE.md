# FFIII-smart-importer

- Plan completo en `PLAN.md`. Contrato front ↔ back en `docs/api.md`. Briefs de cada agente en `docs/agents/`.
- Dos agentes: back trabaja solo en `backend/`, `config/` y `docs/api.md`; front trabaja solo en `frontend/`.
- Nunca commit ni push a `main`: cada tarea en su rama (`back/...` o `front/...`) y PR contra `main`. El dueño del repo mergea.
- Un cambio de contrato lo propone el back en `docs/api.md` (con versión y changelog) en un PR propio, antes de implementarlo.
- **El repo es público.** Nunca commitear datos personales: nombres reales, CUIT, números de cuenta o tarjeta, tokens, rutas locales ni extractos reales. Todo eso va en `.env` y `config/*.yaml` locales (ignorados por git); en el repo solo `.env.example` y `config/*.example.yaml` con valores genéricos.
- Los tokens de Firefly y la API key de Anthropic nunca salen del backend.
- Los scripts de `referencia/` son la base de los lectores PDF; no se modifican salvo para quitar datos personales.
