# Fase 2: separar la interfaz del análisis

Punto de partida: `v1.0`, lo que se entregó y presentó en el Seminario Integrador (noviembre de 2026). Todo lo de esta fase va en la rama **`fase-2`**. `main`, `Santi` y la etiqueta `v1.0` no se tocan hasta que el equipo decida integrar.

## Por qué

La interfaz está hecha en Streamlit, y varias cosas que queremos mejorar no dependen del diseño sino de esa herramienta:

- **Cada interacción vuelve a correr Python.** El mapa 2D se desmonta y se vuelve a dibujar en cada actualización (causa y pruebas en `decisiones.md`, "Mapa 2D: parpadeo al actualizarse"). Por eso no puede moverse fluido junto al video.
- **La disposición de la pantalla está limitada.** Con el video panorámico, la cancha queda debajo del borde de la pantalla, y hay dos barras de tiempo: la del video y la del dashboard.
- **Los estilos dependen de detalles internos** de una versión puntual de Streamlit, así que actualizar es riesgoso.

Lo que nos ata menos de lo que parece: en `backend/src/` (análisis, calibración, base de datos) solo `db/supabase_client.py` importa Streamlit. Lo que hay que separar es el SQL que quedó en `frontend/app/components/tagging.py`.

## Decisión (22/12/2026)

**API en Python (FastAPI) + interfaz en React**, sobre el mismo `backend/src/` y la misma base SQLite.

| Opción | A favor | En contra | |
|---|---|---|---|
| A. Seguir en Streamlit y pulirlo | poco trabajo | no resuelve el mapa ni la disposición | descartada |
| B. Streamlit con la Mesa táctica como componente propio | arregla la pantalla principal | la aplicación queda partida entre dos formas de trabajar | descartada |
| **C. FastAPI + React, migrando por vistas** | resuelve la causa; el análisis no se reescribe | un segundo lenguaje, y más trabajo | **elegida** |

**Qué cambia respecto de `7-stack-tecnologico.md`.** Ahí se descartó React + FastAPI por dos motivos, que se cubren así:
- *Dos entornos de dependencias:* Node hace falta solo para desarrollar. El club recibe la interfaz ya compilada, servida por el mismo proceso de Python.
- *Uso sin internet:* se mantiene. Todo corre en la laptop, con un solo comando y sin recursos externos.

## Un repositorio, no dos

Se evaluó separar en un repositorio de front y otro de back. **Queda uno solo, con dos carpetas**, `backend/` y `frontend/` (hecho el 22/12/2026):
- Un cambio que toca la API y la pantalla es un solo commit. Con dos repositorios hay que coordinar dos versiones y saber cuál va con cuál.
- El club sigue clonando un repositorio y levantando el sistema con un comando.
- La documentación y el historial quedan juntos.
- Dos repositorios convienen cuando hay equipos o publicaciones independientes. Somos tres personas y una sola instalación.
- Es reversible: `frontend/` se puede separar más adelante conservando su historial.

## Pasos

Streamlit sigue funcionando sobre los mismos datos hasta el último paso, así que siempre hay una versión usable.

| Paso | Qué |
|---|---|
| 1. Estabilizar | instalación reproducible, mapa bien orientado, tests automáticos |
| 2. Separar | carpetas `backend/` y `frontend/`; SQL de `tagging.py` a `backend/src/db/`; API en `backend/` |
| 3. Mesa táctica nueva | video y cancha a la vista, una sola barra de tiempo con los tags marcados, mismos atajos. El navegador recibe las posiciones una vez y anima solo |
| 4. Migrar el resto | Clips, Patrones, Jugadores, Semáforo, Usuarios |
| 5. Probar con usuarios | recorridos automáticos en el navegador, accesibilidad, y tareas reales con un DT |

El avance está en `STATUS.md`. Lo hecho en los pasos 3 y 4, en `decisiones.md` ("Interfaz nueva en React: las cinco vistas").

**Cuándo se retira Streamlit:** cuando la interfaz nueva se haya usado con un partido real, un DT la haya probado y el club la reciba compilada, sin instalar Node (desde el 23/12/2026, con Docker: `docs/despliegue.md`). Hasta entonces se mantienen las dos.

## Método de trabajo

Está en `AGENTS.md`: cómo empezar, qué reglas sigue cada parte, qué verificar antes de entregar y qué va en cada documento.
