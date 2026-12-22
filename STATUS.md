# STATUS — Veta Analytics

Actualizado: 22/12/2026. Cómo se mantiene este archivo: `AGENTS.md`.

## Objetivo

Fase 2: separar la interfaz del análisis (API en FastAPI + interfaz en React) sin dejar de tener una versión usable. Plan y motivos en `docs/context/9-fase-2.md`.

## Dónde está cada cosa

| Rama o etiqueta | Qué es |
|---|---|
| `v1.0`, `Santi` | la entrega del Seminario (noviembre de 2026). No se toca |
| `main` | anterior a la entrega: no tiene los últimos 70 commits de `Santi`. No se toca |
| `fase-2` | trabajo actual. Sale de `Santi` + `main`. **Solo local: no está en GitHub** |

## Avance

| Paso | Estado |
|---|---|
| 1. Estabilizar | **hecho**, commiteado en `fase-2`. Falta probarlo con un partido real |
| 2. Separar | **en curso**: carpetas `backend/` y `frontend/` hechas y commiteadas. Siguen el SQL de `tagging.py` y la API |
| 3. Mesa táctica nueva | pendiente |
| 4. Migrar el resto de las vistas | pendiente |
| 5. Probar con usuarios | pendiente |

**Paso 1** (detalle en `decisiones.md`, "Fase 2, paso 1"):
- instalación reproducible con `backend/constraints.txt`; el video vuelve a cargar en una instalación nueva;
- la cancha 2D ya no se ve espejada respecto del video;
- tests automáticos y su ejecución en GitHub;
- `AGENTS.md` rehecho y este archivo.

**Paso 2:** carpetas separadas en el mismo repositorio (`decisiones.md`, "Carpetas `backend/` y `frontend/`", con la tabla de rutas viejas y nuevas).

## Verificaciones (22/12/2026, macOS, Python 3.12)

| Qué | Resultado |
|---|---|
| Instalación desde cero de `backend/requirements-tests.txt` + tests | pasó, 23 de 23 |
| Instalación desde cero de `backend/requirements.txt` (con el detector) | pasó, sin conflictos; el detector importa |
| Tests en esa instalación completa | pasó, 23 de 23 |
| Después de separar las carpetas: tests | pasó, 25 de 25 (sin repetir la instalación completa) |
| Después de separar las carpetas: mismos resultados de análisis que antes | pasó, solo con datos de prueba |
| Mapa y reproducción de video en el navegador (Chromium) | pasó, con datos de prueba |
| Workflow de GitHub Actions | **sin correr**: necesita que la rama esté en GitHub |
| Partido real, detección y línea base `sportivo_min` | **sin correr**: los videos y parquets no están en esta copia |
| Sync con Supabase | **sin correr** |

## Pendientes y bloqueos

- **Subir `fase-2` a GitHub:** falta el OK de Santi. Sin eso no corren los tests automáticos ni la ven Nico y Luci.
- **Avisar a Nico y a Luci:** cambiaron las carpetas. En GitHub no tienen nada sin integrar; si tienen cambios sin subir en `src/` o `app/`, van en las carpetas nuevas.
- **Avisar a Nico:** se corrigió la orientación en `map_view.py` y `player_stats_view.py`.
- **Avisar a Luci:** el paso 2 mueve el SQL de `tagging.py` a `backend/src/db/`.
- **Decidir:** `time_sec` con 2 decimales sesga la velocidad máxima en videos de 30 cuadros por segundo. Corregirlo cambia métricas ya informadas.
- **Decidir:** el repositorio es público y `docs/context/1.1-analisis-de-entrevistas.md` tiene nombres y citas de los entrevistados.
- **De antes de la fase 2:** aplicar la seguridad de Supabase en el proyecto real (Nico; pasos en `8-base-de-datos-hibrida.md`). También `docs/pendiente_luci.md` y `docs/pendiente_nico_medidas_cancha.md`.

## Próximo paso

Paso 2, lo que falta: mover el SQL de `tagging.py` a `backend/src/db/` con los tests actuales como red, y después la API mínima que necesita la Mesa táctica (ingreso, partidos, posiciones, video y tags).
