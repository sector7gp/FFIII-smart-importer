# Backend — FFIII-smart-importer

- Leé `docs/agents/AGENT_BACK.md` antes de empezar.
- Python 3.12. Correr tests con `pytest`. Formato con `ruff format`, lint con `ruff check`.
- Nunca hacer POST a Firefly ni llamar a la API de Anthropic en tests: usar transporte mock.
- No hay Firefly III de prueba: se trabaja sobre el real (decisión del dueño, 25/12/2026), con su usuario real. Leer está permitido (GET, `accounts`, `categories`, `plan`). Escribir (`push`, `cargar`, `rollback` o cualquier POST/PUT/DELETE) solo con el OK explícito del dueño para esa carga.
- Toda transacción creada lleva los tags `ff3imp` y `ff3imp:<lote_id>` (PLAN.md §10.1).
- Los lectores PDF necesitan `pdftotext` (paquete poppler).
- Haiku solo categoriza lo que no resolvieron `reglas.yaml` ni la caché; nunca crea categorías ni pisa una entrada confirmada.
- `push` (CLI) siempre corre primero el plan y pide confirmación salvo `--yes`.
- Importes con `Decimal`, nunca float. Fechas sin hora, zona `America/Argentina/Buenos_Aires`.
- Un lote cuyo control de saldo no cierra al centavo se rechaza entero.
- Las reglas de normalización están en `PLAN.md` §6: no cambiarlas sin preguntar en el PR.
- Fixtures en `backend/tests/fixtures`: anonimizados (sin nombre, CUIT, ni número de cuenta o tarjeta reales).
- La lógica vive en `servicio.py`; los routers de la API y la CLI solo la llaman.
- Cada endpoint de `docs/api.md` tiene test. El OpenAPI (`/openapi.json`) tiene que coincidir con `docs/api.md`.
- Un usuario nunca puede ver ni cargar subidas de otro usuario.
