# STATUS — Veta Analytics

Actualizado: 24/12/2026. Cómo se mantiene este archivo: `AGENTS.md`.

## Objetivo

Fase 2: separar la interfaz del análisis (API en FastAPI + interfaz en React) sin dejar de tener una versión usable. Plan y motivos en `docs/context/9-fase-2.md`.

## Dónde está cada cosa

| Rama o etiqueta | Qué es |
|---|---|
| `v1.0`, `Santi` | la entrega del Seminario (noviembre de 2026). No se toca |
| `main` | anterior a la entrega: no tiene los últimos 70 commits de `Santi`. No se toca |
| `fase-2` | trabajo actual, subido a GitHub. No está integrado en `main` |
| `landing` | sale de `fase-2` y le suma la página de presentación (`landing/`), subida a GitHub. **Sin publicar** |

## Avance

| Paso | Estado |
|---|---|
| 1. Estabilizar | hecho |
| 2. Separar (carpetas, SQL, API) | hecho |
| 3. Mesa táctica nueva | hecho |
| 4. Migrar Clips, Patrones, Jugadores, Semáforo y Usuarios | hecho |
| Informe del partido, sin IA: gráficos animados, página para compartir y PDF (pedido de Santi) | hecho, con el OK de Santi; falta que lo use un DT |
| Procesar un partido desde la pantalla, sin consola (elegido por el asistente, con el OK de Santi para avanzar) | hecho y probado con el detector real en un minuto de video; falta un tiempo entero |
| Identidad de marca (colores, tipografías y logo) | hecho; falta la opinión de un DT |
| Mesa táctica en una pantalla y marcas dibujadas sobre el video (pedido de Santi) | hecho; falta la opinión de un DT |
| Transiciones entre pantallas y gráficos que se dibujan (pedido de Santi) | hecho, con el OK de Santi |
| Despliegue en un servidor (`docs/despliegue.md`) | preparado y probado con Docker en la MacBook; **en pausa** (Santi, 23/12/2026), sin ningún servidor |
| En la PC de escritorio de Santi, con Tailscale (`docs/despliegue.md`, punto 5) | **funcionando**: se ve en la PC y en el celular de Santi. Falta probar que vuelva sola al reiniciar |
| Landing de portfolio y video de 30 s (`landing/`) | hecho, en la rama `landing`; falta que Santi la vea y decidir dónde se publica |
| 5. Probar con usuarios | **en curso**: recorridos automáticos y accesibilidad automática hechos. Falta probar con personas |

**Los análisis de la fase 2 dan lo mismo que `v1.0` con los partidos reales, salvo el bloque,** que ya no descarta a los jugadores abiertos (`decisiones.md`). La interfaz nueva todavía no la usó un DT: para trabajar en el club, seguir usando Streamlit.

Detalle en `decisiones.md`: "Fase 2, paso 1", "Carpetas `backend/` y `frontend/`", "API del backend…", "Interfaz nueva en React", "Informe del partido, sin IA", "Informe animado y página para compartir", "Identidad de marca en la interfaz nueva", "Marcas en el video y Mesa táctica en una pantalla", "Procesar un partido desde la pantalla", "El detector real en la fase 2", "Transiciones entre pantallas y gráficos que se dibujan", "La interfaz en un iPhone emulado", "En una PC propia, con Tailscale", "Landing y video de presentación", "El bloque ya no descarta a los jugadores abiertos" y "Error propio al separar las carpetas".

## Verificaciones (24/12/2026, macOS, Python 3.12)

| Qué | Resultado |
|---|---|
| Tests de Python, incluidos los del navegador (Chromium) y los 3 de la landing | pasó, 129 de 129 |
| Tests de la interfaz sin navegador (`npm test`) | pasó, 15 de 15 |
| Sistema completo con Docker (`tests/despliegue.sh`), publicar Sportivo – Crecer y pasar los datos de la laptop | pasó, en contenedores locales |
| Celular: seis vistas con Sportivo – Crecer en un iPhone emulado (WebKit), vertical y horizontal, con el dedo | pasó. En el celular de Santi abre; falta recorrerlo entero |
| Accesibilidad automática (axe, WCAG 2.2 AA), seis vistas y celular | 0 problemas |
| Mesa táctica de 1280 × 720 a 1920 × 960, con Sportivo – Crecer y un video 16:9 (Chromium y WebKit) | entra sin deslizar |
| Marcas sobre el video en los dos tiempos de Sportivo – Crecer | caen en los pies, también al final |
| Streamlit después de compartir la lógica: sus vistas con los cuatro roles | pasó |
| Instalación desde cero con el detector, en `venv/` | pasó |
| Jugadores y momentos de los partidos reales contra `v1.0` | idénticos |
| Informe con Sportivo – Crecer: pantalla y página para compartir (Chromium y WebKit, 1280 y 390 px, con y sin JavaScript), PDF (Chromium) | revisado; sin probar en un teléfono ni por WhatsApp |
| "Dónde se jugó" contra el video, en los 10 minutos más extremos | coincide |
| Cargar los dos tiempos de Sportivo – Crecer desde la pantalla, con las detecciones guardadas (Chromium; WebKit hasta marcar la cancha) | pasó: 0,08 y 0,18 m contra la calibración vigente; 0,17 m donde se movió la cámara |
| Transiciones y gráficos a mitad de camino, en Chromium y WebKit; el cambio de vista, también en el motor de Safari de la MacBook | revisado |
| Firefox, tablet física, lector de pantalla | **sin probar**; Safari, el menú, Usuarios y la Mesa táctica anterior (en WebKit de Playwright pasa todo) |
| Detección y línea base `sportivo_min` | idéntica a la del 16/10/2026 |
| Un minuto del video original del iPhone, desde la pantalla y con el detector real | pasó: 98 % de los jugadores a 0,10 m de lo ya procesado |
| Sync con Supabase | **sin correr** |

GitHub Actions corre todos los tests en cada push: el estado se ve en la pestaña Actions.

## Pendientes y bloqueos

**Para decidir (Santi):**
- Cuando se retome el despliegue: servidor y dominio, y si la primera instalación es para mostrar el proyecto (partido simulado) o para el club. Para subir partidos reales hace falta la autorización del club.
- La landing: dónde publicarla, y si Nico y Luci aparecen con nombre (hoy dice "tres estudiantes"). Enlaza al repositorio, así que antes va el punto siguiente.
- El repositorio es público y `docs/context/1.1-analisis-de-entrevistas.md` tiene nombres y citas de los entrevistados: anonimizarlo o pasar el repositorio a privado.
- `time_sec` con 2 decimales sesga la velocidad máxima en videos de 30 cuadros por segundo. Corregirlo cambia métricas ya informadas.

**Para avisar:**
- **A Nico y a Luci:** cambiaron las carpetas. Si tienen cambios sin subir en `src/` o `app/`, van en las nuevas.
- **A Nico:** cambiaron `map_view.py` (la geometría del bloque está en `backend/src/analysis/bloque.py` y ya no descarta a los jugadores abiertos: cambian amplitud, profundidad y área), `player_stats_view.py`, `roster_view.py`, `team_selector.py`, `tactical_patterns_view.py` y `team_repo.py`.
- **A Luci:** el SQL de `tagging.py` está en `backend/src/db/eventos_repo.py`.
- **A los dos:** si procesaron un 2.º tiempo con `fase-2` antes del arreglo de `lados.py`, rehacer sus patrones.

**Falta hacer:**
- Procesar un tiempo entero desde "Cargar un partido" (~25 min). Espera a que Santi libere espacio o formatee la Mac; antes de formatear, copiar los videos, `data/` y la clave de Roboflow, que no están en GitHub.
- Medir en un partido entero cuántos números cambian de persona, y de equipo, a mitad de camino.
- Probar la instalación en un servidor real, y desde una tablet.
- Definir cómo llevar un partido nuevo de la Mac a la PC: `publicar.py` espera un servidor Linux.
- De antes de la fase 2: aplicar la seguridad de Supabase en el proyecto real (Nico; pasos en `8-base-de-datos-hibrida.md`), `docs/pendiente_luci.md` y `docs/pendiente_nico_medidas_cancha.md`.

## Próximo paso

Que un DT use la interfaz nueva con Sportivo – Crecer y tareas concretas, y arme un informe.
