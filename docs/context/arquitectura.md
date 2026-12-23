# Arquitectura y stack técnico

## Stack

- **Lenguaje:** Python 3.10+
- **Detección:** modelo propio en Roboflow (RF-DETR Small, 4 clases: `player`/`goalkeeper`/`referee`/`ball`), vía paquete `inference` — no `ultralytics.YOLO` (ver `decisiones.md`)
- **Tracking:** `supervision.ByteTrack()`
- **Visión & geometría:** OpenCV (homografía)
- **Interfaz:** Streamlit (dashboard de la entrega) y, desde la fase 2, React + TypeScript (Vite)
- **API:** FastAPI, en la misma laptop
- **Base de datos:** SQLite (serverless)
- **Procesamiento de video:** FFmpeg / MoviePy

> Nota: el modelo inicial (YOLOv8n + `ultralytics`, 2 clases) se reemplazó el 17/08/2026 — ver `decisiones.md`. Este archivo y el `README.md` reflejan el pipeline **actual**.

## Estructura real de carpetas

```
backend/      Python: análisis, datos, API y herramientas de consola
  api/        FastAPI: sesión, partidos y tags (main), jugadores y momentos (analisis), plantel, semáforo y usuarios (club), cargar un partido (cargas)
  src/        detection, homography, analysis, db, utils
  scripts/    CLIs
  db/         SQL de la nube (Supabase)
frontend/     lo que se ve en el navegador
  src/        interfaz nueva (React): vistas, componentes, api, lib
  app/        dashboard de la entrega (Streamlit)
  mockup/     referencia visual
data/         videos, salidas, base y respaldos, compartida por las dos partes (fuera de Git)
docs/  tests/
```

El detalle, archivo por archivo, está en `README.md` ("Estructura").

**Regla de dependencia:** `frontend/` usa `backend/`, nunca al revés.

## Flujo de datos (pipeline)

```
video (.mp4)
   → backend/src/detection/run_inference.py  (RF-DETR Small + ByteTrack)
   → *_coords.parquet                         (player/goalkeeper/referee/ball + track_id)
   → *_limpio.mp4 y *_tracked.mp4             (el video sin cajas, para la interfaz nueva, y con cajas, para Streamlit)
   → backend/src/homography/calibrate.py     (homografía manual, 4 puntos)
   → *_coords_field.parquet                   (coordenadas en metros reales)
   → backend/api/main.py → frontend/src/      (interfaz nueva)
   → frontend/app/main.py                     (dashboard Streamlit)
```

Con un servidor (opcional, `docs/despliegue.md`), el pipeline corre igual en la laptop y `backend/scripts/publicar.py` sube el parquet y el video. Allá corren la API y la interfaz, con su propia base.

Formato de intercambio entre etapas: `.parquet` con columnas `frame`, `time_sec`, `track_id`, `class_name`, coordenadas. Se mantiene estable entre versiones del modelo de detección para no romper etapas downstream.
