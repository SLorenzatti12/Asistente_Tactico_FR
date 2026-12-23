# STATUS — Veta Analytics

Actualizado: 23/12/2026. Cómo se mantiene este archivo: `AGENTS.md`.

## Objetivo

Fase 2: separar la interfaz del análisis (API en FastAPI + interfaz en React) sin dejar de tener una versión usable. Plan y motivos en `docs/context/9-fase-2.md`.

## Dónde está cada cosa

| Rama o etiqueta | Qué es |
|---|---|
| `v1.0`, `Santi` | la entrega del Seminario (noviembre de 2026). No se toca |
| `main` | anterior a la entrega: no tiene los últimos 70 commits de `Santi`. No se toca |
| `fase-2` | trabajo actual, subido a GitHub. No está integrado en `main` |

## Avance

| Paso | Estado |
|---|---|
| 1. Estabilizar | hecho |
| 2. Separar (carpetas, SQL, API) | hecho |
| 3. Mesa táctica nueva | hecho |
| 4. Migrar Clips, Patrones, Jugadores, Semáforo y Usuarios | hecho |
| Informe del partido, sin IA: gráficos animados, página para compartir y PDF (pedido de Santi) | hecho; falta la opinión de Santi y que lo use un DT |
| Procesar un partido desde la pantalla, sin consola (elegido por el asistente, con el OK de Santi para avanzar) | hecho; **falta probarlo con el detector real** |
| Identidad de marca (colores, tipografías y logo) | hecho; falta la opinión de un DT |
| Mesa táctica en una pantalla y marcas dibujadas sobre el video (pedido de Santi) | hecho; falta la opinión de un DT |
| Despliegue en un servidor (`docs/despliegue.md`) | preparado y probado con Docker en la MacBook; **en pausa** (Santi, 23/12/2026), sin ningún servidor |
| 5. Probar con usuarios | **en curso**: recorridos automáticos y accesibilidad automática hechos. Falta probar con personas |

**Los análisis de la fase 2 dan lo mismo que `v1.0` con los partidos reales.** La interfaz nueva todavía no la usó un DT: para trabajar en el club, seguir usando Streamlit.

Detalle en `decisiones.md`: "Fase 2, paso 1", "Carpetas `backend/` y `frontend/`", "API del backend…", "Interfaz nueva en React", "Informe del partido, sin IA", "Informe animado y página para compartir", "Identidad de marca en la interfaz nueva", "Marcas en el video y Mesa táctica en una pantalla", "Procesar un partido desde la pantalla" y "Error propio al separar las carpetas".

## Verificaciones (23/12/2026, macOS, Python 3.12)

| Qué | Resultado |
|---|---|
| Tests de Python, incluidos los del navegador (Chromium) | pasó, 121 de 121 |
| Tests de la interfaz sin navegador (`npm test`) | pasó, 15 de 15 |
| Sistema completo con Docker (`tests/despliegue.sh`), publicar Sportivo – Crecer y pasar los datos de la laptop | pasó, en contenedores locales |
| Ancho de celular (390 px), seis vistas con el partido simulado | nada se corta; sin probar en un teléfono |
| Accesibilidad automática (axe, WCAG 2.2 AA), seis vistas y celular | 0 problemas |
| Mesa táctica de 1280 × 720 a 1920 × 960, con Sportivo – Crecer y un video 16:9 (Chromium y WebKit) | entra sin deslizar |
| Marcas sobre el video en los dos tiempos de Sportivo – Crecer | caen en los pies, también al final |
| Streamlit después de compartir la lógica: sus vistas con los cuatro roles | pasó |
| Instalación desde cero con el detector | pasó antes de separar las carpetas; no se repitió |
| Jugadores y momentos de los partidos reales contra `v1.0` | idénticos |
| Informe con Sportivo – Crecer: pantalla y página para compartir (Chromium y WebKit, 1280 y 390 px, con y sin JavaScript), PDF (Chromium) | revisado; sin probar en un teléfono ni por WhatsApp |
| "Dónde se jugó" contra el video, en los 10 minutos más extremos | coincide |
| Cargar los dos tiempos de Sportivo – Crecer desde la pantalla, con las detecciones guardadas (Chromium; WebKit hasta marcar la cancha) | pasó: 0,08 y 0,18 m contra la calibración vigente; 0,17 m donde se movió la cámara |
| Firefox, tablet física, lector de pantalla | **sin probar**; Safari, el menú, Usuarios y la Mesa táctica anterior (en WebKit de Playwright pasa todo) |
| Detección y línea base `sportivo_min` | **sin correr** en la fase 2. Tampoco se corrió el detector desde que escribe además el video sin cajas |
| Sync con Supabase | **sin correr** |

GitHub Actions corre todos los tests en cada push: el estado se ve en la pestaña Actions.

## Pendientes y bloqueos

**Para decidir (Santi):**
- Cuando se retome el despliegue: servidor y dominio, y si la primera instalación es para mostrar el proyecto (partido simulado) o para el club. Para subir partidos reales hace falta la autorización del club.
- El repositorio es público y `docs/context/1.1-analisis-de-entrevistas.md` tiene nombres y citas de los entrevistados: anonimizarlo o pasar el repositorio a privado.
- `time_sec` con 2 decimales sesga la velocidad máxima en videos de 30 cuadros por segundo. Corregirlo cambia métricas ya informadas.

**Para avisar:**
- **A Nico y a Luci:** cambiaron las carpetas. Si tienen cambios sin subir en `src/` o `app/`, van en las nuevas.
- **A Nico:** cambiaron `map_view.py` (la geometría del bloque ahora está en `backend/src/analysis/bloque.py`), `player_stats_view.py`, `roster_view.py`, `team_selector.py`, `tactical_patterns_view.py` y `team_repo.py`.
- **A Luci:** el SQL de `tagging.py` está en `backend/src/db/eventos_repo.py`.
- **A los dos:** si procesaron un 2.º tiempo con `fase-2` antes del arreglo de `lados.py`, rehacer sus patrones.

**Falta hacer:**
- Procesar un video nuevo desde "Cargar un partido", con el detector instalado y `ROBOFLOW_API_KEY` en el `.env`.
- Probar la instalación en un servidor real, y desde una tablet y un teléfono.
- De antes de la fase 2: aplicar la seguridad de Supabase en el proyecto real (Nico; pasos en `8-base-de-datos-hibrida.md`), `docs/pendiente_luci.md` y `docs/pendiente_nico_medidas_cancha.md`.

## Próximo paso

Que un DT use la interfaz nueva con Sportivo – Crecer y tareas concretas, y arme un informe.
