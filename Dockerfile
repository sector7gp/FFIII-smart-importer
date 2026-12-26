# Imagen única: la API sirve también el front (PLAN.md §4).
# La configuración y los datos no van adentro: se montan en /app. Ver compose.yaml.

# El build del front es igual para cualquier procesador: corre siempre en el nativo.
FROM --platform=$BUILDPLATFORM node:24-slim AS front
WORKDIR /front
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
# pdftotext para leer los PDF; tzdata para las fechas de Argentina.
RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils tzdata \
    && rm -rf /var/lib/apt/lists/*
COPY backend/pyproject.toml /tmp/backend/
COPY backend/src /tmp/backend/src
RUN pip install --no-cache-dir /tmp/backend && rm -rf /tmp/backend
COPY --from=front /front/dist /srv/front

ENV FF3IMP_FRONT=/srv/front PYTHONUNBUFFERED=1
WORKDIR /app
RUN mkdir data && chown 1000:1000 data
USER 1000:1000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --start-interval=1s \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/', timeout=4)"]
# Un solo proceso: las cargas se turnan en memoria, no usar --workers.
# Se confía en X-Forwarded-Proto de cualquier origen: solo decide si la cookie es Secure.
CMD ["uvicorn", "--factory", "ff3imp.api:crear_app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*"]
