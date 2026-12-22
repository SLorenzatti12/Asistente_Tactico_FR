"""
Veta Analytics — Plantel del equipo
==========================================
Nico — alta/baja del plantel de un equipo. Se carga UNA SOLA VEZ por
equipo (no por partido, no hay que retipear nombres cada semana) y se
reutiliza en el semáforo de todos los partidos de ese equipo — ver
frontend/app/components/team_selector.py para cómo se asigna un equipo a un
partido. Persiste en SQLite local (tabla `roster`, ver
backend/src/db/roster_repo.py) y se sincroniza a Supabase (tabla `players`) con
backend/scripts/sync_to_cloud.py.

Rediseño (27/10/2026, Santi con el OK de Nico): vista propia "Plantel"
(dentro de Semáforo, ver semaforo_view.py), con:
- elegir el equipo, o crear uno nuevo;
- la plantilla como planilla editable: apellido, nombre y dorsal
  (opcional), con agregar, corregir y sacar filas, y "Guardar cambios";
- importar la plantilla del club desde un CSV (apellido, nombre[, dorsal]).

Sin el permiso `gestionar_plantel` (cuerpo técnico, solo lectura) se ve la
lista sin editar; el permiso se vuelve a chequear acá adentro. Cada alta,
corrección y baja queda en el registro de accesos, con quién la hizo: son
datos personales de los jugadores (ver la sección 5.2 del informe).
"""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

# backend/src/ es hermano de frontend/app/, no un subdirectorio — no queda en sys.path solo
# por correr `streamlit run frontend/app/main.py` (a diferencia de components/, que
# sí queda porque Streamlit agrega el directorio del script principal).
_BACKEND = Path(__file__).resolve().parents[3] / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from components.sesion import puede, usuario_actual  # noqa: E402
from src.db import registro_repo, team_repo  # noqa: E402
from src.db import roster_repo as repo  # noqa: E402
from src.db.plantel import aplicar, cambios_plantel, nuevos_del_csv  # noqa: E402

_COLUMNAS = ["Apellido", "Nombre", "Dorsal"]


def _tabla(jugadores: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([{"id": p["id"], "Apellido": p.get("apellido") or "", "Nombre": p.get("nombre") or "",
                          "Dorsal": p["jersey_number"]} for p in jugadores],
                        columns=["id", *_COLUMNAS]).astype({"Dorsal": "Int64"})


def _elegir_equipo(equipo_por_defecto: int | None, editable: bool) -> int | None:
    equipos = team_repo.list_teams()
    col_eq, col_nuevo = st.columns([3, 1], vertical_alignment="bottom")
    if editable:
        with col_nuevo.popover("Nuevo equipo", icon=":material/add:", width="stretch"):
            nombre = st.text_input("Nombre del equipo o categoría", key="plantel_nuevo_equipo",
                                   placeholder="Ej.: Sportivo Belgrano — Reserva")
            if st.button("Crear equipo", key="plantel_crear_equipo", type="primary"):
                if not nombre.strip():
                    st.warning("Escribí un nombre.")
                else:
                    try:
                        nuevo = team_repo.create_team(nombre.strip())
                    except ValueError as e:
                        st.warning(str(e))
                    else:
                        registro_repo.registrar("equipo_creado", usuario_actual(), objetivo=nombre.strip())
                        st.session_state["plantel_equipo"] = nuevo
                        st.rerun()
    if not equipos:
        col_eq.info("Todavía no hay equipos. Creá uno con «Nuevo equipo».")
        return None
    ids = [e["id"] for e in equipos]
    if st.session_state.get("plantel_equipo") not in ids:
        st.session_state["plantel_equipo"] = equipo_por_defecto if equipo_por_defecto in ids else ids[0]
    return col_eq.selectbox("Equipo", ids, key="plantel_equipo",
                            format_func=lambda i: next(e["name"] for e in equipos if e["id"] == i))


def render_plantel(equipo_por_defecto: int | None = None, solo_lectura: bool = False) -> None:
    """Vista del plantel: elegir o crear el equipo y editar su plantilla."""
    repo.init_roster_table()
    editable = not solo_lectura and puede("gestionar_plantel")
    team_id = _elegir_equipo(equipo_por_defecto, editable)
    if team_id is None:
        return
    jugadores = repo.list_players_raw(team_id)

    if not editable:
        st.caption("Solo lectura: tu rol no modifica el plantel.")
        if jugadores:
            tabla = _tabla(jugadores).drop(columns="id")
            tabla["Dorsal"] = tabla["Dorsal"].map(lambda d: "—" if pd.isna(d) else str(d))
            st.dataframe(tabla, hide_index=True, width="stretch")
        else:
            st.info("Todavía no hay jugadores cargados para este equipo.")
        return

    st.caption("La plantilla se carga una vez por equipo y se usa en el semáforo de todos sus partidos. "
               "Editá las celdas, agregá filas al final o seleccioná filas y borralas; después, «Guardar cambios».")
    clave = f"plantel_editor_{team_id}_{st.session_state.get('_plantel_version', 0)}"
    editado = st.data_editor(
        _tabla(jugadores), key=clave, num_rows="dynamic", hide_index=True, width="stretch",
        column_config={
            "id": None,
            "Apellido": st.column_config.TextColumn("Apellido", required=True, max_chars=60),
            "Nombre": st.column_config.TextColumn("Nombre", max_chars=60),
            "Dorsal": st.column_config.NumberColumn("Dorsal", min_value=0, max_value=99, step=1,
                                                    help="Opcional"),
        },
    )
    cambios = cambios_plantel(jugadores, editado)
    for error in cambios["errores"]:
        st.error(error)
    resumen = [f"{len(cambios[k])} {t}" for k, t in (("altas", "nuevos"), ("ediciones", "corregidos"),
                                                       ("bajas", "a sacar")) if cambios[k]]
    col_guardar, col_resumen = st.columns([1, 3], vertical_alignment="center")
    if col_guardar.button("Guardar cambios", type="primary", icon=":material/save:", key="plantel_guardar",
                          disabled=not resumen or bool(cambios["errores"]), width="stretch"):
        aplicar(team_id, cambios, usuario_actual())
        st.session_state["_plantel_version"] = st.session_state.get("_plantel_version", 0) + 1
        st.toast("Plantel guardado: " + ", ".join(resumen))
        st.rerun()
    col_resumen.caption("Cambios sin guardar: " + ", ".join(resumen) if resumen else f"{len(jugadores)} jugadores.")

    with st.expander("Importar la plantilla desde un CSV"):
        st.caption("Columnas: apellido, nombre y (opcional) dorsal, separadas por coma o punto y coma. "
                   "Desde Excel: Archivo → Guardar como → CSV. Se agregan al plantel; no se borra a nadie.")
        archivo = st.file_uploader("Archivo CSV", type=["csv"], key=f"plantel_csv_{team_id}",
                                   label_visibility="collapsed")
        if archivo is not None:
            try:
                importados = nuevos_del_csv(archivo.getvalue(), jugadores)
            except ValueError as e:
                st.error(f"No se pudo leer el CSV: {e}")
                return
            nuevos = importados["altas"]
            for error in importados["errores"]:
                st.error(error)
            st.write(f"{len(nuevos)} jugadores para agregar"
                     + (f" ({importados['repetidos']} ya estaban)" if importados["repetidos"] else ""))
            if nuevos and st.button(f"Agregar {len(nuevos)} jugadores", key="plantel_importar", type="primary"):
                aplicar(team_id, {"altas": nuevos, "ediciones": [], "bajas": []}, usuario_actual())
                st.session_state["_plantel_version"] = st.session_state.get("_plantel_version", 0) + 1
                st.toast(f"Importados {len(nuevos)} jugadores")
                st.rerun()
