# Frontend — FFIII-smart-importer

- Leé `docs/agents/AGENT_FRONT.md` antes de empezar.
- React + TypeScript + Vite. Cliente de API generado desde `/openapi.json` del backend (no escribir fetch a mano).
- Mientras el endpoint no exista, usar mocks (MSW) con la forma exacta de `docs/api.md`.
- Mocks con datos ficticios: nada de nombres, CUIT, cuentas o tarjetas reales.
- No guardar tokens ni datos financieros en localStorage/sessionStorage; la sesión es la cookie del backend.
- Importes con formato es-AR (1.234,56) y la moneda; negativos en rojo; fechas dd/mm/aaaa.
- Pantallas simples y sobrias; tablas legibles en notebook.
