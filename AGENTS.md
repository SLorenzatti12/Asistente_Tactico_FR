# AGENTS.md — Veta Analytics

Cómo se trabaja en este repositorio. Ante una duda, vale lo que ya hace el proyecto; si hace falta una excepción, se documenta.

Análisis táctico **post-partido** para fútbol amateur (Liga de San Francisco, Córdoba): toma el video de una cámara fija, sigue a los jugadores, lleva las posiciones a metros y las muestra en un dashboard. Corre en la laptop del club, sin internet.

| Para saber… | Leer |
|---|---|
| en qué estamos y qué sigue | `STATUS.md` |
| instalar, usar, estructura de carpetas | `README.md` |
| por qué algo es como es | `docs/context/decisiones.md` |
| hacia dónde va la fase 2 | `docs/context/9-fase-2.md` |

---

## Al empezar

- Leer este archivo y `STATUS.md`, y **verificar contra el código**: el resumen puede estar desactualizado.
- Revisar en qué rama se está. La fase 2 va en `fase-2`. **`main`, `Santi` y la etiqueta `v1.0` son la entrega: no se tocan** sin acuerdo del equipo.
- Antes de editar, leer el módulo y quién lo usa. Buscar si ya existe una función equivalente, y reutilizarla o ampliarla.

## Al cambiar

- **Limitar el cambio a lo pedido.** No reformatear archivos enteros, no modificar módulos ajenos al pedido ni agregar capas para necesidades futuras.
- **Todo en español:** código, comentarios, docstrings y mensajes. Los nombres de librerías y términos técnicos establecidos (DataFrame, tracking, parquet) quedan como están.
- **Avisar al tocar archivos de otra persona.** `map_view.py` y `player_stats_view.py` son de Nico; `tagging.py`, de Luci. Anotarlo en `STATUS.md`.
- **Dependencias:** no agregar ni actualizar sin motivo. Van con versión exacta en `backend/requirements.txt`; después de cambiarlo, regenerar `backend/constraints.txt`.
- **Validar antes de afirmar.** Un hallazgo se verifica contra los datos o el video, no contra la lógica del código.
- **Documentar la calibración, no solo el número.** "El umbral es 50%" no es un argumento; "subí de 25% a 50% porque con 25% marcaba un tercio del plantel" sí.
- **Menos funciones sólidas antes que más funciones dudosas.** `no_repliega` y `cobertura_banda` se descartaron por falta de evidencia y quedaron como esqueletos con la explicación adentro.
- Los comandos se corren **desde la raíz del repositorio**, con `python3` (`python` no siempre existe).

---

## Backend (`backend/`): análisis, datos y API

En `backend/src/` está la lógica; en `backend/api/`, la API.

- **Dependencia en un solo sentido:** `frontend/` usa `backend/`, nunca al revés.
- **Responsabilidades:** `backend/src/` tiene la lógica y no conoce ni la pantalla ni HTTP. La API recibe el pedido, valida, llama a `backend/src/` y responde. El SQL vive solo en `backend/src/db/`.
- **Contrato entre etapas:** el `.parquet` (abajo). **Contrato con la interfaz:** el OpenAPI que FastAPI genera del código; no se escribe otro a mano (`npm run tipos` lo regenera). Un cambio de contrato se hace junto con quienes lo consumen, en el mismo commit.
- **Validar toda entrada** en la API, tomando solo los campos permitidos y acotando tamaños. Nunca una ruta de archivo que venga del navegador.
- **Permisos en el servidor**, con `usuarios_repo.puede()`. Ocultar un botón no reemplaza ese control.
- **Errores:** mensaje genérico y claro para el usuario; el detalle, en la terminal.
- **Base de datos:** las migraciones agregan columnas o tablas y no rompen una base existente. Lo que se registra como historial no se edita.
- **Todo funciona sin internet.** Lo que la necesita (Supabase, Roboflow) es opcional, y si falta da un error claro sin impedir el arranque.
- **Umbrales y métricas:** no se cambian sin medir y mostrar antes el efecto sobre los partidos reales.

## Frontend (`frontend/`): lo que se ve en el navegador

- **`frontend/app/` (Streamlit)** sigue siendo la versión en uso hasta terminar la migración. Ahí se corrigen errores; las pantallas nuevas van en la interfaz React, en `frontend/src/`.
- **Llamadas a la API** solo desde `frontend/src/api/`, nunca directo desde una pantalla.
- **Sin recursos externos:** fuentes, íconos y librerías van incluidos en la compilación.
- **Estilos** en hojas de estilo, con los colores definidos en un solo lugar. Sin estilos en línea, salvo para posiciones que se calculan (jugadores en la cancha, tiempo en la barra).
- **Un color, un significado.** Los de local y visitante no se usan para otra cosa, y ningún dato se distingue solo por el color.
- **Estados:** toda carga muestra que está cargando, vacía o con error, y se puede reintentar. Mientras se guarda, el botón queda deshabilitado, para no duplicar un tag.
- **Al migrar una pantalla** se conservan filtros, permisos, atajos y saltos al video.
- **Textos** para el cuerpo técnico: sin nombres de archivos, comandos ni parámetros.

## Datos personales y secretos

- **El repositorio es público.** Nunca van nombres de jugadores, videos, credenciales ni bases en el código, los tests, `STATUS.md` o los commits. En los ejemplos, datos inventados.
- Los datos de jugadores no se mandan a servicios externos ni se escriben en la consola. La única salida es el sync manual a Supabase.
- Los secretos van en `.env`, fuera de Git. Al agregar una variable, sumarla a `.env.example`.

---

## Antes de entregar

1. **`python3 -m pytest`** (dependencias en `backend/requirements-tests.txt`). Un error corregido deja un test que fallaba antes del arreglo.
2. **Análisis:** probar contra los parquets reales de `data/outputs/`, no solo con datos sintéticos. Varios errores importantes aparecieron recién ahí. Si no están en la máquina, decirlo.
3. **Detección o seguimiento:** comparar con la línea base de `sportivo_min` (`decisiones.md`).
4. **Interfaz:** abrirla en el navegador, además de correr `tests/test_interfaz.py` (con la interfaz compilada; si no, se saltea). Revisar 1440 px de ancho y tablet.
5. **Documentar:** la decisión en `decisiones.md` (qué, por qué, lo medido y los límites), lo que cambia para quien usa el sistema en `README.md`, y actualizar `STATUS.md`.
6. **Informar** qué cambió, qué se verificó y qué quedó sin probar. Una excepción a estas reglas se explica.

## `STATUS.md`

- Contiene objetivo, avances, trabajo en curso, pendientes y bloqueos, verificaciones y próximo paso, con fecha.
- Distingue **local**, **commiteado**, **subido a GitHub**, **integrado en `main`** y **probado con un partido real**. Dice qué pruebas pasaron, fallaron o no se corrieron.
- Se **reemplaza** lo viejo, no se acumula. Las decisiones van en `decisiones.md` y acá solo se enlazan. Sin conversaciones, código ni logs.
- Hasta 100 líneas. Si hay trabajo de otra persona anotado, se conserva.

## Git

- Este repo se reescribió dos veces con `git filter-repo` por archivos pesados. **Antes de `git add`, revisar `git status`**, y agregar por nombre.
- Nunca se suben `venv/`, `models/`, `frontend/app/static/`, `.mp4`, `.parquet` ni `.pt`. Los videos y parquets de `data/` se regeneran con el pipeline.
- Commits chicos, en español, que digan qué cambia y por qué. Subir a GitHub o integrar en `main`, solo con acuerdo.

---

## Formato de datos

El `.parquet` que consume todo el análisis tiene estas columnas:

| columna | descripción |
|---|---|
| `frame` | número de frame |
| `time_sec` | segundo del video |
| `track_id` | ID del track (ByteTrack). `-1` para la pelota |
| `class_name` | `player` / `goalkeeper` / `referee` / `ball` |
| `x1,y1,x2,y2`, `cx`, `feet_y` | bounding box en píxeles |
| `conf` | confianza de la detección |
| `field_x` | posición en metros sobre el eje largo (0–105) |
| `field_y` | posición en metros sobre el eje ancho (0–68) |
| `team` | `home` / `away` / NaN (solo en `player` y `goalkeeper`) |

Cancha de referencia: **105m × 68m**, origen (0,0) en esquina superior izquierda.

**No cambiar este formato sin revisar todos los consumidores** — `calibrate.py`,
los tres módulos de `backend/src/analysis/`, y los componentes del dashboard dependen de él.

---

## Limitaciones conocidas — NO intentar resolver sin leer esto

Estas no son tareas pendientes por olvido. Son decisiones tomadas con motivo documentado.

**El tracking fragmenta identidades.** Un mismo jugador puede aparecer bajo varios
`track_id` (ByteTrack pierde el track tras una oclusión y asigna uno nuevo). Un mismo
`track_id` también puede tener filas de clases distintas (`player` en unos frames,
`goalkeeper` o `referee` en otros). Antes atribuíamos eso a que ByteTrack "reciclaba IDs
entre clases"; en realidad gran parte era un bug nuestro en `run_inference.py`, corregido
el 16/10/2026: los nombres de clase quedaban desalineados con las cajas. ByteTrack nunca
reutiliza un número. Lo que queda es real pero menor: el detector etiqueta distinto a la
misma persona según el frame (sobre todo arquero/jugador), y en oclusiones un track puede
saltar a otra persona (el tracker no distingue clases). Por eso las métricas son "por track", no "por jugador", y la
distancia recorrida es un piso, no el total real. `tactical_patterns.py` detecta
candidatos a fusión pero **no fusiona automáticamente** — una fusión errónea contamina
dos jugadores en silencio; no fusionar deja el problema visible.

**La homografía asume cámara fija.** Si la cámara panea, la calibración de 4 puntos
deja de ser válida a los pocos segundos. Medido: un video con paneo dio 1.828 tracks
en 10 minutos; el mismo pipeline sobre un clip estable de 45s dio 68.

**La homografía tiembla ~0.1 m por frame** incluso con el jugador quieto. Sin suavizar,
la distancia recorrida queda sobreestimada ~15%. Por eso `player_stats.py` aplica una
mediana móvil sobre las trayectorias antes de medir.

**La pelota se detecta mal** (recall bajo, objeto de pocos píxeles, pocos ejemplos de
entrenamiento). Por eso `tactical_patterns.py` infiere las fases de juego por geometría
del bloque, **no por posesión**.

**El sistema mide posición, no intención.** Un jugador puede despegarse de su línea por
razones tácticamente correctas: desmarque para recibir, marca personal, basculación.
Validado con un DT mirando el video: los tres casos de mayor severidad eran falsos
positivos por esta razón. Por eso los umbrales de evidencia son altos y los patrones se
reportan como señales para revisar en video, **nunca como diagnósticos**.

**Los umbrales están calibrados contra datos reales**, con el número que los justifica
documentado en el comentario de cada constante. No cambiarlos sin medir el efecto sobre
los parquets de `data/outputs/`.
