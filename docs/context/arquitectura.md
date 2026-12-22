# Arquitectura y stack técnico

## Stack

- **Lenguaje:** Python 3.10+
- **Detección:** modelo propio en Roboflow (RF-DETR Small, 4 clases: `player`/`goalkeeper`/`referee`/`ball`), vía paquete `inference` — no `ultralytics.YOLO` (ver `decisiones.md`)
- **Tracking:** `supervision.ByteTrack()`
- **Visión & geometría:** OpenCV (homografía)
- **Interfaz:** Streamlit
- **Base de datos:** SQLite (serverless)
- **Procesamiento de video:** FFmpeg / MoviePy

> Nota: el modelo inicial (YOLOv8n + `ultralytics`, 2 clases) se reemplazó el 17/08/2026 — ver `decisiones.md`. Este archivo y el `README.md` reflejan el pipeline **actual**.

## Estructura real de carpetas

```
backend/      Python: análisis, datos y herramientas de consola
  src/        detection, homography, analysis, db, utils
  scripts/    CLIs
  db/         SQL de la nube (Supabase)
frontend/     lo que se ve en el navegador
  app/        dashboard actual (Streamlit); la interfaz nueva va al lado (ver 9-fase-2.md)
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
   → backend/src/homography/calibrate.py     (homografía manual, 4 puntos)
   → *_coords_field.parquet                   (coordenadas en metros reales)
   → frontend/app/main.py                     (dashboard Streamlit)
```

Formato de intercambio entre etapas: `.parquet` con columnas `frame`, `time_sec`, `track_id`, `class_name`, coordenadas. Se mantiene estable entre versiones del modelo de detección para no romper etapas downstream.
