"""
Analizador Táctico — Asignación de equipo/categoría por partido
==================================================
Nico — el sistema soporta más de un plantel independiente (ej. Primera,
Reserva). Este componente deja elegir o crear el equipo que jugó el
partido actual, y lo recuerda (tabla local `match_team`, ver
backend/src/db/team_repo.py) para no tener que reelegirlo cada vez que se reabre
el partido. El plantel (roster_view.py) y el semáforo (tagging.py) usan
el `team_id` que devuelve esta función.

Si `match_name` es uno de los dos tiempos de un partido (`partido_tiempos`,
ver backend/src/db/partido_repo.py — feature de Santi), el equipo se asigna a los
dos tiempos a la vez: antes, cambiarlo acá para un tiempo dejaba al otro
con la asignación vieja.
"""
import sys
from pathlib import Path

import streamlit as st

_SRC = Path(__file__).resolve().parents[3] / "backend" / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from db import partido_repo  # noqa: E402
from db import team_repo as repo  # noqa: E402


def _asignar_equipo(match_name: str, team_id: int) -> None:
    """Asigna el equipo a `match_name` y, si pertenece a un partido de dos
    tiempos, también al otro tiempo."""
    repo.set_match_team(match_name, team_id)
    otro = partido_repo.otro_tiempo(match_name)
    if otro:
        repo.set_match_team(otro["match_name"], team_id)


def render_team_selector(match_name: str) -> dict | None:
    """Muestra el selector de equipo/categoría para `match_name` y
    devuelve {"team_id", "team_name"} del equipo asignado, o None si
    todavía no se asignó ninguno."""
    repo.init_teams_table()
    partido_repo.init_partidos_table()

    equipos = repo.list_teams()
    asignado = repo.get_match_team(match_name)

    nombres = [t["name"] for t in equipos]
    idx = nombres.index(asignado["team_name"]) if asignado and asignado["team_name"] in nombres else None

    col_sel, col_new = st.columns([2, 1])
    with col_sel:
        elegido = st.selectbox(
            "Equipo / categoría de este partido",
            nombres,
            index=idx,
            placeholder="Elegí un equipo...",
            key=f"team_select_{match_name}",
        ) if nombres else None
        if elegido and (asignado is None or asignado["team_name"] != elegido):
            team_id = next(t["id"] for t in equipos if t["name"] == elegido)
            _asignar_equipo(match_name, team_id)
            st.rerun()

    with col_new:
        with st.popover("➕ Nuevo equipo", width="stretch"):
            nuevo_nombre = st.text_input("Nombre del equipo", key=f"new_team_name_{match_name}")
            if st.button("Crear y asignar", key=f"create_team_{match_name}"):
                if not nuevo_nombre.strip():
                    st.warning("Ingresá un nombre.")
                elif nuevo_nombre.strip() in nombres:
                    st.warning("Ya existe un equipo con ese nombre.")
                else:
                    team_id = repo.create_team(nuevo_nombre)
                    _asignar_equipo(match_name, team_id)
                    st.rerun()

    return repo.get_match_team(match_name)
