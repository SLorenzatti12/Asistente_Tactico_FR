# Veta Analytics para un servidor: la API y la interfaz compilada. Cómo usarlo: docs/despliegue.md
FROM node:24-slim AS interfaz
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3.12-slim
# ffmpeg: solo para generar el video del partido de demostración (crear_demo.py).
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements-servidor.txt backend/constraints.txt backend/
RUN pip install --no-cache-dir -r backend/requirements-servidor.txt
COPY backend backend
COPY --from=interfaz /app/frontend/dist frontend/dist
# Corre sin privilegios, y data/ es lo único que puede escribir.
RUN useradd --uid 1000 veta && mkdir -p data/outputs && chown -R veta data
USER veta
EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=60s --start-interval=2s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/')"]
CMD ["uvicorn", "api.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
