# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project context

Contexto persistente del proyecto para Claude Code. Los archivos importados abajo se cargan automáticamente en cada sesión — mantenerlos actualizados a medida que cambian decisiones o arquitectura.

@AGENTS.md
@STATUS.md
@docs/context/overview.md
@docs/context/arquitectura.md
@docs/context/decisiones.md
@docs/context/proyecto-analizador-tactico.md
@docs/context/0-validacion-de-problema.md
@docs/context/1-validacion-de-soluciones.md
@docs/context/1.1-analisis-de-entrevistas.md
@docs/context/2-sprint-0.md
@docs/context/3-setup-organizacional.md
@docs/context/4-mvp.md
@docs/context/5-riesgos-y-toma-de-decisiones.md
@docs/context/6-planificacion.md
@docs/context/7-stack-tecnologico.md
@docs/context/8-base-de-datos-hibrida.md
@docs/context/9-fase-2.md

`README.md` es la portada del proyecto (Veta Analytics): qué hace, instalación, uso y mantenimiento, al día con el stack actual. Para arquitectura y decisiones, la fuente de verdad sigue siendo `docs/context/` (`arquitectura.md` y `decisiones.md`).

## Setup y comandos

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r backend/requirements.txt

# Primer administrador (una vez por laptop; la contraseña se pide por teclado)
python3 backend/scripts/usuarios.py crear <usuario> --nombre "Nombre Apellido" --rol admin

# Levantar el dashboard (entry point real, no app.py)
streamlit run frontend/app/main.py

# Interfaz nueva (fase 2): compilar y levantar la API, que también la sirve → http://127.0.0.1:8000
(cd frontend && npm ci && npm run build)
python3 backend/api/main.py
#    Desarrollando la interfaz: la API en una terminal y `npm run dev` en frontend/ en otra.
#    Si cambió la API: `npm run tipos` en frontend/ (regenera openapi.json y esquema.ts; un test lo controla).
```

El dashboard pide usuario y contraseña (login local, sin internet; ver "Login local y roles" y "Seguridad: checklist de la Clase 21" en `decisiones.md`). Escucha solo en `localhost` y en el navegador muestra errores genéricos; para ver el traceback al desarrollar: `STREAMLIT_CLIENT_SHOW_ERROR_DETAILS=full streamlit run frontend/app/main.py`. Para AppTest, iniciar la sesión con `at.session_state["usuario_id"] = <id>` antes del primer `run()`, apuntar `DB_PATH` de `usuarios_repo`, `registro_repo` y `respaldo` a una copia de la base, y `ANALIZADOR_DIR_RESPALDOS` a una carpeta temporal (si no, el respaldo automático del ingreso escribe en `data/respaldos/`).

```bash
# Respaldo de la base, calibraciones y parquets (el dashboard hace uno automático al ingresar, cada 24 h)
python3 backend/scripts/respaldo.py crear [--destino /Volumes/PENDRIVE/respaldos]
python3 backend/scripts/respaldo.py listar
python3 backend/scripts/respaldo.py restaurar data/respaldos/respaldo_<fecha> [--con-archivos]
python3 backend/scripts/usuarios.py registro      # últimos accesos y cambios
```

**Después de cambiar algo en `backend/src/`, reiniciar el dashboard.** Streamlit recarga solo los módulos de `frontend/app/` cuando cambian; los de `backend/src/` quedan en memoria con la versión vieja, y la mezcla puede romper (28/10/2026: la vista de Patrones nueva pedía un criterio que el `tactical_patterns` en memoria no tenía → `KeyError`). AppTest no lo detecta porque arranca de cero.

Tests con pytest (`tests/`; en GitHub corren en cada push). No hay linter ni build configurados. Qué cubren: `decisiones.md`, "Fase 2, paso 1".

```bash
pip install -r backend/requirements-tests.txt    # una vez
python3 -m playwright install chromium           # una vez; los usa tests/test_interfaz.py
(cd frontend && npm test && npm run build)       # sin compilar, los tests del navegador se saltean
python3 -m pytest
```

Después de cambiar `backend/requirements.txt`, regenerar `backend/constraints.txt` (el comando está en su encabezado). Para verificar un cambio de UI sin depender del navegador, se puede usar `streamlit.testing.v1.AppTest` para correr `frontend/app/main.py` real y clickear widgets por `key` desde un script — ver cualquier sesión reciente que haya tocado `frontend/app/` para el patrón.

Para probar el dashboard sin un video/pipeline real, generar datos sintéticos:

```bash
python backend/scripts/make_sample_parquet.py   # crea data/outputs/demo_field.parquet
```

Pipeline completo sobre un video real (offline, por etapas — ver "Flujo de datos" en `arquitectura.md`):

```bash
# 0. (opcional) bajar un partido de YouTube a data/videos/
python backend/scripts/download_video.py "<url>" --start 00:05:00 --duration 00:10:00

# (Lo mismo, sin consola: "Cargar un partido" en la interfaz nueva.)
# 1. Detección + tracking (requiere ROBOFLOW_API_KEY en el entorno)
export ROBOFLOW_API_KEY="..."
python backend/src/detection/run_inference.py data/videos/<clip>.mp4

# 2. Homografía: calibrar (una vez por cámara/ángulo) y aplicar.
#    Las medidas de la cancha son por estadio (default 105×68): cargarlo una vez
#    y pasarlo al calibrar — quedan copiadas en la calibración y en el parquet.
python backend/scripts/estadios.py alta "<estadio>" --largo <m> --ancho <m>
python backend/src/homography/calibrate.py data/videos/<clip>.mp4 --estadio "<estadio>"
#    (o, con puntos medidos sobre la imagen en vez de clics:
#     --puntos-archivo data/calibracion/<clip>_puntos_f<N>.json)
python backend/src/homography/calibrate.py data/videos/<clip>.mp4 --apply data/outputs/<clip>_coords.parquet

# Procedencia: cada parquet guarda de dónde viene (script, parámetros, commit,
# versiones y la cadena hasta el SHA-256 del video; ver backend/src/utils/procedencia.py)
python3 backend/scripts/ver_procedencia.py data/outputs/<clip>_coords_field_patrones.parquet [--verificar]

# Rehacer el video anotado (H.264, cajas en todos los frames) desde el parquet, sin el detector
python backend/scripts/regenerar_video_anotado.py data/videos/<clip>.mp4 data/outputs/<clip>_coords.parquet
# Sin el parquet, la copia sin cajas (*_limpio.mp4), que es la que muestra la interfaz nueva
python backend/scripts/regenerar_video_anotado.py data/videos/<clip>.mp4

# Partido de dos tiempos: un video por tiempo, cada uno procesado por separado
# (su parquet, calibración, dirección de ataque y equipos). Si llegó un solo
# archivo con todo, cortarlo primero (no se detecta el entretiempo solo):
python backend/scripts/cortar_video.py data/videos/<partido>.mp4 --en 47:30   # → <partido>_t1.mp4 / _t2.mp4
python backend/scripts/partidos.py alta "<partido>" --t1 <video_t1> --t2 <video_t2> --estadio "<estadio>"
#    Calibración del 2° tiempo propagada desde la del 1° (avisa si la cámara se movió):
python backend/src/homography/calibrate.py data/videos/<video_t2>.mp4 --desde-calibracion data/videos/<video_t1>.mp4
```

Sync manual a la nube (Supabase) — solo con internet, nunca requerido en cancha; ver `8-base-de-datos-hibrida.md` para el setup (proyecto Supabase, `backend/db/schema_cloud.sql` y después `backend/db/rls_cloud.sql`, bucket privado `match-videos`, `.env` a partir de `.env.example`). El sync usa la clave **secreta** (`SUPABASE_SECRET_KEY`, solo en el `.env` de la máquina que sincroniza): con RLS activada, la pública no tiene acceso. `python3 backend/scripts/verificar_rls.py` lo comprueba contra el proyecto real:

```bash
python backend/scripts/sync_to_cloud.py --all
python backend/scripts/sync_to_cloud.py <match_name>
```

## Interfaz nueva (`backend/api/` y `frontend/src/`)

Motivos, diseño y límites en `decisiones.md` ("API del backend…" e "Interfaz nueva en React"). Las pantallas nuevas van acá, no en Streamlit.

- `backend/api/`: `main.py` (partidos, posiciones, video, tags, paradas, botones; sirve `frontend/dist`), `posiciones.py` (el formato por columnas de las posiciones, que comparten la Mesa táctica y las jugadas del informe), `sesion.py` (cookie, `con_permiso`, `NombrePartido`), `analisis.py` (jugadores, momentos y sus calificaciones, informe), `club.py` (equipos, plantel, semáforo, usuarios, registro), `cargas.py` (cargar un partido). Sin SQL ni cálculo: llaman a `backend/src/`.
- Lógica compartida con Streamlit: `backend/src/partidos.py`, `analysis/jugadores.py`, `analysis/momentos.py`, `analysis/bloque.py` (geometría del bloque), `db/plantel.py`.
- **Cargar un partido** (`decisiones.md`, "Procesar un partido desde la pantalla"): `backend/src/procesamiento.py` corre los mismos comandos de consola, cada uno en su proceso y de a uno. En qué paso está un video se lee de los archivos (`siguiente()`); la cola está en memoria. Solo ve los videos con `data/videos/<nombre>_carga.json`: a los procesados por consola no les toca la calibración. Pantallas: `vistas/Cargar.tsx`, `componentes/MarcarCancha.tsx` y `lib/referencias.ts` (cómo se llama cada punto y línea de `calibrate.py`; si se agrega uno allá, va también acá). Un paso nuevo se agrega en `siguiente()`, `_comando()`, el `Literal` de `api/cargas.py` y `PASOS`.
- `analysis/informe.py`: lo que se informa de un tiempo y con qué mínimo de jugadores a la vista. Las frases las arma `lib/informe.ts`, con reglas fijas y sin IA: solo afirma lo que supera el error medido. `componentes/HojaInforme.tsx` es la hoja, `GraficosInforme.tsx` los gráficos (SVG, para que salgan en papel y sin JavaScript) y `vistas/Informe.tsx` la edición. `InformeSuelto.tsx` arma la página para compartir, con el mismo programa y los datos adentro: lo destildado se saca del archivo, no se esconde. El informe es del partido entero: no va dentro de `PartidoAbierto`.
- `frontend/src/`: `App.tsx` (sesión, encabezado, partido abierto, saltos entre vistas), `vistas/` (una por pantalla), `componentes/` (`Cancha` en un lienzo, `VideoPartido` = el video con las marcas dibujadas encima, `Veta` = barra de tiempo, `Tagueo`, `basicos`, `movimiento.ts` = transiciones y entrada de los gráficos), `lib/` (cálculo sin React, con tests; `reloj.ts` lleva el tiempo del video), `api/cliente.ts` (único lugar que llama a la API), `estilos.css` (colores solo en `:root`; el cian es de la interfaz, nunca de un equipo).
- **Despliegue** (`docs/despliegue.md`; motivos en `decisiones.md`, "Despliegue en un servidor"): `Dockerfile`, `compose.yaml`, `Caddyfile`, `backend/requirements-servidor.txt` (solo lo de la API). `backend/scripts/publicar.py` sube un partido por ssh; `backend/scripts/crear_demo.py` arma el partido simulado. `compose.tailscale.yaml` es la variante para una PC propia detrás de Tailscale (sin Caddy; solo escucha en `127.0.0.1`). `VETA_DEMO=1` habilita la entrada sin contraseña, y se cierra sola si hay partidos sin el prefijo `demo_`. `sh tests/despliegue.sh` prueba todo junto.
- **Landing** (`landing/`, `landing/README.md`; motivos en `decisiones.md`, "Landing y video de presentación"): página aparte, en JavaScript y three.js, sin la API. Una sola escena (`src/escena.js`) para la página y para el video (`src/pelicula.js`, que filma `herramientas/filmar.py`). Solo datos del partido simulado.
- La CSP prohíbe `eval` y recursos externos; en Playwright, `wait_for_function` no anda (usar `_hasta` de `tests/test_interfaz.py`).

## Arquitectura del dashboard (`frontend/app/`)

`frontend/app/main.py` es el único entry point real (Santi) y actúa de orquestador: mantiene `st.session_state`, resuelve qué partido está seleccionado (`match_selector()`, dentro del popover "Partido" del encabezado; busca `*_field.parquet` en `data/outputs/` y agrupa los dos tiempos de un partido registrado en `partido_tiempos`, con un selector de tiempo) y monta en el layout las funciones que exponen los módulos de `frontend/app/components/` — cada componente es dueño de su propia lógica y estado, `main.py` no la duplica. Aspecto: el del mockup de `frontend/mockup/` (solo oscuro; tokens `--at-*` en `main.py`, estilos atados a `.at-*` y `.st-key-*`, no a `data-testid`). Navegación: selector de vista en el encabezado (`VISTAS`), y solo se dibuja la vista elegida. Cualquier salto de tiempo (`_pending_seek_time`) lleva a la Mesa táctica y mueve el video (`_pedir_salto`); si salió de una tarjeta de Patrones, "Volver a Patrones" regresa a ella:

- `map_view.py` — mapa 2D (Plotly) + panel de métricas tácticas, a partir del DataFrame `frame, time_sec, track_id, class_name, field_x, field_y[, team]`.
- `video_sync.py` — reproductor de video custom (Custom Component v2) que expone `video.currentTime` a Python; reemplaza a `st.video()` porque ese no permite leer en qué segundo va la reproducción. Acepta `salto={"id", "t"}` para llevar el video a un segundo (cada id se aplica una vez), y escucha los atajos de teclado (espacio, flechas, 1–9 para tagear, L/V para el equipo, D para el juego detenido); los tags por teclado los guarda `main.py` con las funciones de `tagging.py`. Videos de hasta 200 MB: hardlink autogenerado en `frontend/app/static/` (gitignorado, no tocar a mano; ahí queda solo el del partido abierto). Más grandes: un servidor local con *range requests* que arranca solo con el dashboard (Streamlit no sirve estáticos de más de 200 MB, y desactiva todos si `frontend/app/static/` pasa 1 GB). Con `clips={"id", "desde", "lista"}` reproduce una lista de tramos uno detrás de otro (la usa la vista Clips).
- `tagging.py` — botonera de tagueo one-click y eventos. Solo la pantalla: el SQL está en `backend/src/db/eventos_repo.py`. Modo solo lectura según el rol (`render_tagging_panel(solo_lectura=...)`, lo decide `main.py`), y `created_by` en cada evento. Cada tag guarda el segundo de la pulsación y su clip (`inicio_sec`/`fin_sec`: `TAG_SEGUNDOS_ANTES` = 5 antes, `TAG_SEGUNDOS_DESPUES` = 10 después). Botón "⏸ Juego detenido" (un toque al parar, otro al reanudar): tabla `paradas`, que Patrones usa en vez de la estimación de `estado_juego.py` cuando el video tiene paradas tagueadas.
- `clips_view.py` — vista Clips: una tarjeta por tag y por parada del partido (con el estilo de las de Patrones), filtradas por tipo y equipo; "Ver clip" reproduce solo ese y "Seguir desde acá", ese y los siguientes, sobre el video anotado (no genera archivos).
- `semaforo_view.py` — vista Semáforo: "Planilla del partido" (por jugador del plantel: minutos y valoración 🔴🟡🟢 del DT, el ayudante y el coordinador; cada usuario solo la columna de su función; por partido, no por video) y "Plantel". Datos en `backend/src/db/semaforo_repo.py`.
- `player_stats_view.py` — estadísticas individuales, sobre `backend/src/analysis/player_stats.py`.
- `team_selector.py`, `roster_view.py`, `video_registry.py` — capa de base de datos híbrida (ver abajo). `roster_view.render_plantel`: elegir o crear equipo, plantilla editable (apellido, nombre, dorsal opcional) e importación desde CSV; solo lectura sin `gestionar_plantel`; altas, correcciones y bajas al registro.
- `sesion.py`, `usuarios_view.py` — login local, menú del usuario, permisos por rol (`puede(...)`) y administración de usuarios (solo admin), sobre `backend/src/db/usuarios_repo.py`.
- `theme.py` — única fuente de colores/tipografía; debe mantenerse sincronizado a mano con `frontend/app/.streamlit/config.toml` (Streamlit no permite leer ese `.toml` desde Python, así que la paleta vive duplicada en los dos lugares a propósito — ver comentarios en ambos archivos si hay que tocar un color).

## Pipeline de datos (`backend/src/`)

Etapas independientes que se corren por CLI, no importadas por el dashboard en tiempo real (ver comandos arriba):

- `backend/src/detection/run_inference.py` — modelo propio en Roboflow (RF-DETR Small, `player`/`goalkeeper`/`referee`/`ball`) vía paquete `inference`, tracking con `supervision.ByteTrack()`. Exporta video anotado, video limpio (`*_limpio.mp4`, sin cajas) y `*_coords.parquet`.
- `backend/src/homography/calibrate.py` — calibración manual de 4 puntos por cámara; transforma píxeles a metros reales (origen (0,0) en la esquina superior izquierda: `field_x` 0–largo arco a arco, `field_y` 0–ancho lateral a lateral). Las medidas de la cancha salen del estadio (`--estadio`, default 105×68 reglamentaria), se copian al JSON de la calibración y viajan en el parquet como `df.attrs["medidas_cancha"]` — leerlas con `medidas_de_df()` de `backend/src/homography/medidas_cancha.py`. Exporta `*_coords_field.parquet`, el formato que consume todo lo demás.
- `backend/src/analysis/team_assignment.py` — infiere equipo (`home`/`away`) por color de camiseta (KMeans sobre el torso), con muestras por track y el pasto estimado del propio video; los tracks de arquero (`tracks_arquero()`: mayormente `goalkeeper`, o más de 20% de filas así y en el lugar donde juega el track) van por geometría.
- `backend/src/analysis/tactical_patterns.py` — fases de bloque (avanza/repliega) y líneas por jugador. Los umbrales que deciden qué cuenta como patrón están en `CRITERIOS_POR_DEFECTO` y se pueden pasar como parámetro (`detectar_patrones(criterios=…)`), para "Probar otros criterios" en la vista Patrones; cambiar los valores por defecto requiere mostrar antes el efecto. No se reportan momentos de tracks con más de 10% de filas `goalkeeper` (`PROPORCION_MAX_ARQUERO_EN_MOMENTO`). Sin detección de posesión confiable (recall bajo de la clase `ball`) — no confundir "fase" con ataque/defensa por posesión.
- `backend/src/analysis/estado_juego.py` — "posible juego detenido" por velocidad colectiva (mediana entre jugadores del desplazamiento en 1 s, bajo un umbral durante una duración mínima; `PARAMETROS_POR_DEFECTO`). `detectar_patrones` lo usa para marcar cada momento (`posible_juego_detenido`), sin sacar ninguno. CLI → `<clip>_estado_juego.parquet`. Si el video tiene paradas tagueadas, la vista Patrones usa esas en su lugar; `backend/scripts/comparar_juego_detenido.py <clip>` compara las dos (solo lee).
- `backend/src/analysis/lados.py` — de qué lado juega cada equipo: frena `tactical_patterns` si un video tiene los dos tiempos juntos, y verifica que los equipos cambien de lado entre el 1° y el 2° tiempo.
- `backend/src/analysis/player_stats.py` — estadísticas por `track_id` a partir del parquet en metros.

El `.parquet` es el contrato entre etapas: se mantiene estable entre versiones del modelo de detección para no romper el resto del pipeline.

## Base de datos híbrida (`backend/src/db/`)

SQLite local (`data/db/analizador.sqlite`) es la única base durante el procesamiento/tagueo en cancha — 100% offline, sin excepciones. Supabase (Postgres + Storage) es una segunda capa opcional, alimentada por un sync manual y unidireccional (local → nube, nunca al revés) que se corre aparte cuando hay internet — nunca bloquea ni es requisito del flujo en cancha. Detalle completo, incluyendo el porqué, en `docs/context/8-base-de-datos-hibrida.md`.

Piezas locales (`backend/src/db/`), cada una dueña de su propia tabla en el mismo archivo SQLite:

- `eventos_repo.py` — tags (`events`), tipos de evento (`event_types`) y paradas; crea también la tabla vieja `semaforo`, que ya no se escribe pero sigue subiendo el sync. Corregir y borrar quedan en el registro. Lo usan `tagging.py` y la API.
- `team_repo.py` — equipos/categorías (soporta más de un plantel, ej. Primera/Reserva) y qué equipo jugó cada partido (`match_team`).
- `estadio_repo.py` — estadios con las medidas de su cancha (`estadios`) y en cuál se jugó cada partido (`match_estadio`). Alta/listado/asignación con `backend/scripts/estadios.py`; lo consume `calibrate.py --estadio`.
- `partido_repo.py` — agrupa los dos videos (uno por tiempo) de un partido (`partido_tiempos`). Alta con `backend/scripts/partidos.py`, que copia equipo y estadio a los dos tiempos. Solo local por ahora.
- `usuarios_repo.py` — usuarios del dashboard (contraseña con hash scrypt, nunca en claro), los cuatro roles, la matriz de permisos y la función en el cuerpo técnico (`FUNCIONES`: DT, ayudante, coordinador; define su columna en el semáforo). Solo local: no se sincroniza.
- `revision_patrones_repo.py` — calificación de cada "momento para revisar" por el cuerpo técnico (útil / correcto tácticamente / no se ve, y comentario), con el criterio con que apareció, y calificación opcional de cada uno de sus tramos. Evidencia para los criterios propios del club.
- `semaforo_repo.py` — minutos y valoraciones por jugador del plantel y por partido (`clave_partido`: los dos tiempos comparten), tablas que solo agregan filas (vale la última). Solo local por ahora.
- `registro_repo.py` — registro de accesos y acciones críticas (tabla `registro`): ingresos y fallidos, cambios de usuarios, respaldos. Fuente del bloqueo por intentos fallidos. Nunca guarda contraseñas. Solo local.
- `respaldo.py` — respaldo verificable (SHA-256 + `integrity_check`) de la base, calibraciones y parquets, y su restauración. CLI: `backend/scripts/respaldo.py`.
- `roster_repo.py` — plantel de jugadores **por equipo**, cargado una sola vez y reutilizado en todos sus partidos (no por partido). Baja = `DELETE` físico, a propósito (no hay soft delete).
- `video_repo.py` — ruta local del video crudo de cada partido, y si ya se subió.
- `local.py` — helpers de solo-lectura sobre `events`/`semaforo` (tablas de `eventos_repo.py`) para el sync.
- `sync.py` — orquesta el sync: plantel como mirror completo por equipo (upsert + borra en la nube lo que ya no está local), sube el video real a un bucket **privado** de Supabase Storage (`match-videos`), y sincroniza eventos/calificaciones. Todo vía `backend/scripts/sync_to_cloud.py`, nunca desde un botón de Streamlit (subir un video de cientos de MB colgaría la interfaz síncrona de Streamlit).
- `supabase_client.py` — único punto de conexión. `get_client()` y `get_privileged_client()` (el nombre que usa `sync.py`) son el mismo cliente con la clave secreta (`SUPABASE_SECRET_KEY`, o el nombre viejo `SUPABASE_SERVICE_ROLE_KEY`; solo de env/`.env`, nunca de `secrets.toml`) y rechazan la pública; `get_client_publico()` solo para `backend/scripts/verificar_rls.py`.

`backend/db/schema_cloud.sql` es el DDL del lado Supabase — se pega a mano en el SQL Editor del proyecto, es idempotente (`create table if not exists`).
