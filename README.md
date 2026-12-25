# Veta Analytics

**Análisis táctico post-partido para el fútbol regional.** Veta Analytics toma el video de un partido filmado con una cámara fija y le da al cuerpo técnico, en la notebook del club y sin internet:

- la posición de cada jugador en metros sobre la cancha;
- el video y la cancha 2D sincronizados, para revisar el partido;
- métricas de bloque y "momentos para revisar";
- tagueo de jugadas con un clic, con su clip listo para ver;
- la planilla del partido: minutos y valoración de cada jugador.

Funciona **100% sin internet**: en las canchas de la liga no hay conectividad confiable. La nube (Supabase) es opcional y se usa después, con un sync manual.

> **Versión 1.0** (noviembre de 2026), entregada como proyecto final del Seminario Integrador, UTN Facultad Regional San Francisco. Validada con el cuerpo técnico de Sportivo Belgrano sobre un partido real de liga, con los dos tiempos procesados de punta a punta.

**Equipo:** Santiago Lorenzatti (Product Manager), Lucía Pesce (UX/UI y visión artificial), Nicolás Tribolo (arquitectura full-stack e integración).

La fuente de verdad sobre arquitectura y decisiones es `docs/context/` (en particular `arquitectura.md` y `decisiones.md`). Este README cubre qué hace el sistema y cómo instalarlo, usarlo y mantenerlo.

---

## Cómo se usa

1. **Filmar** el partido con una cámara fija, lateral y sin operador (un celular en un trípode alcanza). Un video por tiempo.
2. **Procesar** cada video: detección y seguimiento, calibración a metros y análisis. Desde la interfaz nueva ("Cargar un partido") o por consola.
3. **Revisar** en el dashboard: la Mesa táctica muestra el video y la cancha 2D al mismo tiempo, y Patrones lleva directo a los momentos para revisar.
4. **Taguear y valorar:** el analista marca jugadas y paradas mientras mira; el cuerpo técnico ve los clips y carga minutos y valoraciones en el Semáforo.

---

## Qué hace

| Parte | Qué hace |
|---|---|
| **Detección y seguimiento** | Modelo propio RF-DETR Small, entrenado en Roboflow con cuatro clases (jugador, arquero, árbitro y pelota), con seguimiento de ByteTrack (`backend/src/detection/`) |
| **Calibración** | Homografía por cámara con las medidas reales de cada estadio, control de calidad automático y aviso si la cámara se movió. El 2.º tiempo se calibra a partir del 1.º (`backend/src/homography/`) |
| **Análisis** | Equipo por color de camiseta, estadísticas por jugador, fases del bloque, "momentos para revisar" y "posible juego detenido" (`backend/src/analysis/`). Los momentos son una señal para revisar en video, no un diagnóstico |
| **Mesa táctica** | Video y cancha 2D sincronizados, métricas del bloque y tagueo con un clic o con el teclado |
| **Clips** | Cada tag guarda su clip (5 s antes y 10 s después). La vista Clips los reproduce uno por uno o seguidos, sin generar archivos |
| **Juego detenido** | Botón (o tecla D) para marcar cuándo se para y se reanuda el juego; Patrones usa esas paradas para no confundir una pausa con un error táctico |
| **Jugadores y Patrones** | Estadísticas individuales y momentos para revisar, cada uno con su calificación por el cuerpo técnico |
| **Semáforo** | Plantel del club y, por partido, minutos y valoración del DT, el ayudante y el coordinador |
| **Usuarios** | Login local con cuatro roles: administrador, analista, cuerpo técnico y solo lectura; registro de accesos |
| **Datos** | SQLite local, respaldos automáticos y verificables, procedencia de cada salida del pipeline y sync manual y opcional a Supabase |

---

## Requisitos

- **Python 3.12.** Las versiones de `backend/requirements.txt` están probadas juntas con 3.12.
- **ffmpeg y ffprobe**, para generar los videos y cortarlos. En Mac: `brew install ffmpeg`.
- **Git.**
- **Disco:** ~3 GB para las dependencias (el detector trae PyTorch). Además, ~0,5 GB por partido procesado (video con y sin cajas, y parquets).
- **Desarrollado y probado en macOS** con Apple Silicon: la inferencia usa CoreML (CPU + GPU). En otra plataforma, el dashboard funciona igual; la inferencia va a ser más lenta si no hay aceleración.
- **Solo para procesar videos nuevos:** una API key de Roboflow (`ROBOFLOW_API_KEY`). Para usar el dashboard sobre partidos ya procesados no hace falta.

---

## Instalación desde cero

```bash
# 1. Código
git clone https://github.com/SLorenzatti12/Asistente_Tactico_FR.git
cd Asistente_Tactico_FR

# 2. Entorno y dependencias (fuera de iCloud Drive: ver "Problemas conocidos")
python3.12 -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt

# 3. Primer administrador (la contraseña se pide por teclado; mínimo 8 caracteres)
python3 backend/scripts/usuarios.py crear <usuario> --nombre "Nombre Apellido" --rol admin

# 4. Levantar el dashboard
streamlit run frontend/app/main.py
#    → abre http://localhost:8501
```

La base de datos (`data/db/analizador.sqlite`) se crea sola. No hay scripts de migración: cada módulo de `backend/src/db/` crea su tabla (`CREATE TABLE IF NOT EXISTS`) la primera vez que se usa.

### La interfaz nueva (fase 2)

Reemplaza a Streamlit y usa los mismos usuarios y datos. Hace falta [Node](https://nodejs.org) 22.18 o más nuevo, solo para compilarla:

```bash
cd frontend && npm ci && npm run build && cd ..    # una vez, y después de cada actualización
python3 backend/api/main.py                        # → http://127.0.0.1:8000
```

Se probó con un partido real, pero todavía no la usó un DT: para trabajar en el club, usar Streamlit. Se pueden tener las dos abiertas.

**Informe del partido** (solo en esta interfaz): en qué campo se jugó minuto a minuto, las jugadas que el cuerpo técnico marcó como útiles (se repiten sobre una cancha), los tags y cuánto midió cada bloque. Se arma con reglas fijas, sin IA ni internet. Se revisa, se destilda lo que no sirve, se escriben las conclusiones y se comparte de dos formas:
- **Bajar para compartir:** una página en un solo archivo, con los gráficos animados. Se abre en cualquier navegador, sin el sistema y sin internet.
- **Imprimir o guardar en PDF.**

Lo escrito queda en ese navegador, no en la base ni en el respaldo.

### En un servidor, para entrar desde cualquier lugar

Con Docker se levanta el sistema completo con un comando: la API, la interfaz ya compilada y https. Sirve para mostrar el proyecto con un partido simulado, para el club por internet, para su red wifi o en una PC propia, a la que se entra desde el celular con Tailscale. La guía está en [`docs/despliegue.md`](docs/despliegue.md).

### Probarlo sin un partido real

Con la interfaz nueva, un partido simulado de dos tiempos, con video, tags, plantel y momentos (necesita ffmpeg):

```bash
python3 backend/scripts/crear_demo.py
```

Para Streamlit, uno más simple:

```bash
python3 backend/scripts/make_sample_parquet.py   # crea data/outputs/demo_field.parquet (22 jugadores sintéticos)
python3 backend/scripts/usuarios.py demo         # un usuario de prueba por rol, con contraseñas al azar
```

Al abrir el dashboard aparece el partido `demo_field`, sin video: solo la cancha y las métricas. Los usuarios `*_demo` son para una instalación de prueba o una demostración, **no para la laptop del club**. Se desactivan desde la vista Usuarios.

**Accesos de prueba por rol** (los crea `usuarios.py demo`):

| Usuario | Rol | Qué ve y qué puede hacer |
|---|---|---|
| `admin_demo` | Administrador | Todo, incluida la administración de usuarios y el registro de accesos |
| `analista_demo` | Analista | Todas las vistas; taguea, gestiona el partido y el plantel; el Semáforo en solo lectura |
| `dt_demo` / `ayudante_demo` / `coordinador_demo` | Cuerpo técnico, cada uno con su función | Carga minutos y valora en la columna de su función; eventos y plantel en solo lectura |
| `lector_demo` | Solo lectura | Todas las vistas, en solo lectura; no carga ni modifica nada |

**El plantel lo carga el club**, en Semáforo → Plantel: a mano, como planilla, o importando un CSV con columnas `apellido`, `nombre` y (opcional) `dorsal`. Después, en Semáforo → Planilla del partido, el cuerpo técnico carga minutos y valoraciones. Cada usuario del cuerpo técnico necesita su función (DT, ayudante de campo o coordinador), que la asigna el admin en la vista Usuarios.

---

## Procesar un partido

**Desde la interfaz nueva**, sin consola: menú del usuario → **Cargar un partido** (administrador y analista). Se puede cerrar la página mientras procesa, pero no apagar la computadora.

1. Subir el video, uno por tiempo, y decir en qué estadio se jugó (las medidas se cargan una sola vez).
2. Elegir la franja de la imagen que ocupa la cancha. Ahí empieza a procesar (~80 min por 90 min de video en una Mac con Apple Silicon).
3. Mientras tanto, marcar la cancha: se elige un punto en el dibujo y se toca ese mismo lugar en la imagen. **Hacen falta 6 y conviene marcar 8 o 9**, repartidos. La pantalla dibuja las líneas y dice si calzan; igual hay que mirarlas. En el 2.º tiempo se pueden traer los puntos del 1.º.
4. Si la cámara se movió, la pantalla dice qué parte quedó afuera del análisis y ofrece corregirla: muestra cómo quedan las líneas y pide confirmarlo.

Hace falta la instalación completa, con el detector y `ROBOFLOW_API_KEY` en el `.env`. Si falta algo, la pantalla lo dice. Se probó de punta a punta con un minuto de un partido real; **falta probar un tiempo entero**.

**Por consola**, las mismas etapas una por una. Hace falta para lo que la pantalla no hace: cortar un archivo con los dos tiempos, o corregir la calibración si la cámara se movió más de una vez. Los comandos completos, con todas sus opciones, están en `CLAUDE.md` ("Setup y comandos").

```bash
export ROBOFLOW_API_KEY="..."                                           # solo esta etapa la necesita
python3 backend/src/detection/run_inference.py data/videos/<clip>.mp4           # detección + seguimiento (~80 min por 90 min de video)
python3 backend/scripts/estadios.py alta "<estadio>" --largo <m> --ancho <m>    # una vez por estadio
python3 backend/src/homography/calibrate.py data/videos/<clip>.mp4 --estadio "<estadio>"
python3 backend/src/homography/calibrate.py data/videos/<clip>.mp4 --apply data/outputs/<clip>_coords.parquet
```

Regla de la calibración: se usa solo con el control en **OK** y después de mirar la imagen de superposición (ver `decisiones.md`).

**Partido de dos tiempos:** un video por tiempo, cada uno con su calibración, su dirección de ataque y sus equipos.

```bash
python3 backend/scripts/cortar_video.py data/videos/<partido>.mp4 --en 47:30   # si llegó un solo archivo → _t1 y _t2
python3 backend/scripts/partidos.py alta "<partido>" --t1 <video_t1> --t2 <video_t2> --estadio "<estadio>"
python3 backend/src/homography/calibrate.py data/videos/<video_t2>.mp4 --desde-calibracion data/videos/<video_t1>.mp4
```

**Procedencia:** cada parquet guarda de dónde viene (script, parámetros, commit, versiones y la cadena hasta el SHA-256 del video). Para verla o verificarla:

```bash
python3 backend/scripts/ver_procedencia.py data/outputs/<clip>_coords_field_patrones.parquet --verificar
```

---

## Configuración

Lo que cambia entre instalaciones va en variables de entorno o en un `.env` (copiar `.env.example`). El `.env` **no se sube al repo**: está en `.gitignore`.

| Variable | Para qué | ¿Obligatoria? |
|---|---|---|
| `ROBOFLOW_API_KEY` | El detector de jugadores. La interfaz nueva la lee del `.env`; por consola, hay que exportarla | Solo para procesar videos nuevos |
| `SUPABASE_URL`, `SUPABASE_SECRET_KEY` | Sync a la nube (`backend/scripts/sync_to_cloud.py`). La clave **secreta**: con RLS activada (`backend/db/rls_cloud.sql`) es la única con acceso. Solo en la máquina que sincroniza | No |
| `SUPABASE_KEY` | La clave pública; solo para `backend/scripts/verificar_rls.py`, que comprueba que no tiene acceso | No |
| `ANALIZADOR_DIR_RESPALDOS` | Dónde guardar los respaldos (por defecto `data/respaldos/`) | No; recomendado: otro disco |
| `VETA_DOMINIO`, `VETA_PUERTO`, `VETA_DEMO` | Solo en un servidor: ver `docs/despliegue.md` | No |
| `STREAMLIT_CLIENT_SHOW_ERROR_DETAILS` | `full` para ver el traceback en el navegador mientras se desarrolla | No |

Configuración fija en `frontend/app/.streamlit/config.toml`:
- el dashboard escucha solo en `localhost` (para usarlo desde una tablet en la red local: `--server.address 0.0.0.0`);
- los errores se muestran genéricos en el navegador;
- tema oscuro.

---

## Datos, respaldos y seguridad

**Qué se guarda y dónde (todo local, en `data/`, fuera del repo):**

| Dato | Dónde |
|---|---|
| Usuarios, registro de accesos, eventos tagueados, paradas, semáforo, plantel, equipos, estadios | `data/db/analizador.sqlite` |
| Posiciones de los jugadores | `data/outputs/*.parquet` |
| Calibraciones | `data/outputs/*.json`, `data/calibracion/` |
| Videos | `data/videos/`, `data/outputs/*_tracked.mp4` (con cajas) y `*_limpio.mp4` (sin cajas) |

**Contraseñas:**
- se guardan solo como hash scrypt con sal, nunca en claro;
- mínimo 8 caracteres;
- 5 intentos fallidos seguidos bloquean ese usuario 15 minutos (en un servidor, solo desde donde se hicieron, con un tope de 50 en total);
- la sesión se cierra sola a los 30 minutos sin uso.

**Registro de accesos:** ingresos (también los fallidos), salidas y cambios de usuarios y respaldos, con quién y cuándo. Lo ve el admin en la vista Usuarios, o por consola:

```bash
python3 backend/scripts/usuarios.py registro
```

**Respaldos:** el dashboard hace uno al ingresar, si el último tiene más de 24 h, y conserva los últimos 14. Incluyen la base, las calibraciones y los parquets, cada archivo con su SHA-256. Los videos no van.

```bash
python3 backend/scripts/respaldo.py crear --destino /Volumes/PENDRIVE/respaldos   # copia en otro disco
python3 backend/scripts/respaldo.py listar
python3 backend/scripts/respaldo.py verificar data/respaldos/respaldo_<fecha>
python3 backend/scripts/respaldo.py restaurar data/respaldos/respaldo_<fecha>     # con el dashboard cerrado
```

`restaurar` verifica el respaldo y antes guarda otro del estado actual, así que se puede deshacer. Por defecto restaura solo la base; con `--con-archivos`, también las calibraciones y los parquets.

**Si alguien se olvidó la contraseña:** el admin le pone una nueva desde la vista Usuarios. Si es el único admin:

```bash
python3 backend/scripts/usuarios.py contrasena <usuario>
```

---

## Versiones, actualizar y volver atrás

Cada versión mostrada o entregada lleva una etiqueta de git (`git tag -n1` las lista):

| Etiqueta | Qué es |
|---|---|
| `demo-avance-2026-10-20` | Demo de avance con la cátedra |
| `v1.0` | Versión de la entrega final, con el nombre Veta Analytics |

Para actualizar una instalación:

```bash
python3 backend/scripts/respaldo.py crear          # 1. respaldo antes de actualizar
git pull                                   # 2. código nuevo
pip install -r backend/requirements.txt            # 3. dependencias (por si cambiaron)
(cd frontend && npm ci && npm run build)   # 4. solo si se usa la interfaz nueva
streamlit run frontend/app/main.py                  # 5. probar de punta a punta: ingresar, abrir un partido, taguear
```

**Para volver atrás:**
- **Código:** `git checkout <etiqueta>` y `pip install -r backend/requirements.txt`.
- **Datos:** `python3 backend/scripts/respaldo.py restaurar <respaldo>`.

---

## Estructura

```text
backend/                    # Python: análisis, datos, API y herramientas de consola
  api/                      # API (FastAPI) que usa la interfaz nueva; también la sirve
  src/
    detection/              # run_inference.py (RF-DETR + ByteTrack), video_anotado.py
    homography/             # calibrate.py (calibración, control de calidad, tramos), medidas de cancha
    analysis/               # equipos, estadísticas, patrones, juego detenido, lados, bloque, informe
    db/                     # Repositorios SQLite (uno por tabla), registro, respaldo, sync a Supabase
    utils/                  # procedencia.py: de dónde viene cada salida
  scripts/                  # CLIs: usuarios, respaldo, estadios, partidos, cortar video, sync, procedencia, datos de prueba…
  db/                       # SQL de la nube (Supabase): schema_cloud.sql y rls_cloud.sql
  requirements.txt          # Dependencias; constraints.txt fija también las indirectas
  requirements-servidor.txt # Solo las de la API, para el servidor
frontend/                   # Lo que se ve en el navegador
  src/                      # Interfaz nueva (React): vistas/, componentes/, api/, lib/, estilos.css
  app/                      # Dashboard de la entrega (Streamlit)
    main.py                 # Entry point: encabezado, vistas, login, orquestación
    theme.py                # Colores y tipografía (en espejo con .streamlit/config.toml)
    components/             # Video sincronizado, mapa 2D, tagueo, clips, jugadores, patrones, semáforo, sesión, usuarios…
    static/                 # Generada al correr (hardlink al video abierto). No tocar; está en .gitignore
  mockup/                   # Mockup visual de referencia
landing/                    # La página para mostrar el proyecto y su video (landing/README.md)
data/                       # Videos, salidas, base y respaldos (fuera del repo). La comparten las dos partes
docs/context/               # Contexto del proyecto, arquitectura y decisiones (fuente de verdad)
docs/                       # Bitácoras, plan de testing y notas de validación
tests/                      # Tests automáticos (pytest)
Dockerfile, compose.yaml, Caddyfile   # El sistema en un servidor (docs/despliegue.md)
AGENTS.md                   # Cómo se trabaja en este repositorio
STATUS.md                   # En qué estamos y qué sigue
```

---

## Tests

```bash
pip install -r backend/requirements-tests.txt     # una vez; no necesita el detector
python3 -m playwright install chromium            # una vez, para los de la interfaz
(cd frontend && npm ci && npm test && npm run build)
(cd landing && npm ci && npm run build)            # solo para el test de la landing
python3 -m pytest
```

Usan una base temporal: no tocan `data/`. Sin compilar la interfaz, los del navegador se saltean. En GitHub corren todos en cada push. Qué cubren y qué no: `docs/context/decisiones.md`, "Fase 2, paso 1" e "Interfaz nueva en React".

`sh tests/despliegue.sh` levanta el sistema como en un servidor y lo comprueba. Necesita Docker y libres los puertos 80 y 443; también corre en GitHub.

---

## Límites y problemas conocidos

- **Cámara fija:** la calibración vale mientras la cámara no se mueva. Con una cámara que sigue la jugada, el seguimiento y los metros dejan de ser confiables.
- **Pelota:** la detección de la pelota todavía es baja, así que el sistema no infiere posesión. "Fase del bloque" no es lo mismo que ataque o defensa.
- **Seguimiento fragmentado:** un mismo jugador puede quedar en varios tracks (oclusiones, salidas de cuadro). La vista Jugadores los agrupa como "posiblemente el mismo jugador", sin fusionarlos.
- **Velocidad máxima de jugadores lejos de la cámara:** es orientativa. Con cámara baja, el temblor de la caja en la banda lejana parece un pique.
- **iCloud Drive:** el repo sincronizado con iCloud corrompió archivos (0 bytes) en el pasado. Conviene clonarlo fuera de iCloud, y no arrastrar archivos con Finder.
- **Versiones de las dependencias:** `backend/constraints.txt` fija la versión exacta de cada paquete. Si el video no carga o da error 500 en una instalación vieja, volver a correr `pip install -r backend/requirements.txt`.
- **En la interfaz nueva el video se ve con las cajas rojas viejas:** al partido, procesado antes del 23/12/2026, le falta la copia sin cajas. Se genera desde el video original, sin volver a correr el detector (~2 min por tiempo):

  ```bash
  python3 backend/scripts/regenerar_video_anotado.py data/videos/<video>.mp4
  ```
- **Videos anotados viejos:** los procesados antes del 18/10/2026 (`partido_clip`, `partido_clip2`) están en el códec `mpeg4`, que los navegadores no reproducen. Para regenerarlos en H.264, sin volver a correr el detector:

  ```bash
  python3 backend/scripts/regenerar_video_anotado.py <video> <coords.parquet>
  ```

---

## Sobre el nombre

El proyecto empezó como **Analizador Táctico** y pasó a llamarse **Veta Analytics** en noviembre de 2026. Algunos nombres internos quedan con el nombre de trabajo a propósito, para no romper instalaciones existentes: el repositorio (`Asistente_Tactico_FR`), la base (`data/db/analizador.sqlite`) y la variable `ANALIZADOR_DIR_RESPALDOS`.
