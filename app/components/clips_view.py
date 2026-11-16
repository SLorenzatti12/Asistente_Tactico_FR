"""
Analizador Táctico — Vista Clips
=================================
Santi (12/11/2026). Los clips de los tags del partido: cada tag tiene su
ventana (5 s antes y 10 s después de apretar el botón, ver tagging.py), y cada
parada del botón "Juego detenido" va de que se detuvo a que se reanudó. Se
filtran por tipo y equipo y se reproducen sobre el mismo video anotado de la
Mesa táctica (no se generan archivos nuevos): uno solo, o todos uno detrás de
otro (por ejemplo, todas las salidas del partido), cada uno de su comienzo a
su fin.

16/11/2026: una tarjeta por clip, con el aspecto de las de Patrones, en vez de
la tabla. "Ver clip" reproduce solo ese; "Seguir desde acá", ese y los
siguientes. Los dos suben hasta el video.
"""
import html

import pandas as pd
import streamlit as st

from components.tactical_patterns_view import _ESTILOS
from components.tagging import JUEGO_DETENIDO, format_time, get_events, get_paradas
from components.video_sync import render_video_sincronizado
from theme import TEAM_COLORS, TEAM_LABELS

COLUMNAS = 3
COLOR_PARADA = "#f5b544"   # el ámbar de "Juego detenido" en las tarjetas de Patrones

_ESTILOS_CLIPS = """
<style>
.at-clip-dur { font-family: var(--at-mono, monospace); font-size: 0.8rem; color: var(--at-text-2, #9aa4b2); }
</style>
"""


def _clips(match_name: str) -> pd.DataFrame:
    """Un clip por tag y por parada cerrada, en orden."""
    eventos = get_events(match_name)
    filas = [{"clave": f"e{e.id}", "tipo": e.tag_type, "emoji": e.emoji or "", "equipo": e.team,
              "inicio": float(e.inicio_sec), "fin": float(e.fin_sec), "autor": e.created_by}
             for e in eventos.itertuples()]
    paradas = get_paradas(match_name, solo_cerradas=True)
    filas += [{"clave": f"p{p.id}", "tipo": JUEGO_DETENIDO, "emoji": "⏸", "equipo": None,
               "inicio": float(p.inicio_sec), "fin": float(p.fin_sec), "autor": p.created_by}
              for p in paradas.itertuples()]
    if not filas:
        return pd.DataFrame(columns=["clave", "tipo", "emoji", "equipo", "inicio", "fin", "autor"])
    return pd.DataFrame(filas).sort_values("inicio").reset_index(drop=True)


def _reproducir(desde: int, clave: str, solo: bool) -> None:
    """Pide al video el clip `desde` (solo ese, o ese y los siguientes) y sube hasta el video."""
    anterior = st.session_state.get("_clips_pedido") or {"id": 0}
    st.session_state["_clips_pedido"] = {"id": anterior["id"] + 1, "desde": desde, "clave": clave, "solo": solo}
    st.session_state["_clips_subir"] = True


def _texto_equipo(equipo) -> str:
    return TEAM_LABELS.get(equipo, equipo) if isinstance(equipo, str) else ""


def _html_tarjeta(n: int, total: int, r) -> str:
    if isinstance(r.equipo, str):
        pastilla, color = _texto_equipo(r.equipo), TEAM_COLORS.get(r.equipo, "#ffffff")
    else:
        pastilla, color = "Ambos equipos", COLOR_PARADA
    autor = html.escape(r.autor) if isinstance(r.autor, str) and r.autor else "sin dato"
    titulo = f"{r.emoji} {r.tipo}".strip()
    return f"""
<div class="at-card-head">
  <span class="at-card-type">Clip {n} de {total} · {format_time(r.inicio)}–{format_time(r.fin)}</span>
  <span class="at-card-team" style="color:{color}; border-color:{color}">{html.escape(pastilla)}</span>
</div>
<div class="at-card-title">{html.escape(titulo)}</div>
<div class="at-clip-dur">{r.fin - r.inicio:.0f} s · tagueado por {autor}</div>
"""


def render_clips(match: dict) -> None:
    """La vista: filtros, el video y una tarjeta por clip."""
    match_name = match["name"]
    st.html(_ESTILOS + _ESTILOS_CLIPS)
    clips = _clips(match_name)
    if clips.empty:
        st.info("Todavía no hay tags en este partido. En la Mesa táctica, cada botón de tagueo guarda un clip "
                "de 5 s antes a 10 s después de apretarlo, y «⏸ Juego detenido» guarda la parada entera.")
        return

    with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
        tipos = list(dict.fromkeys(clips["tipo"]))
        elegidos = st.pills("Tipo", tipos, selection_mode="multi", default=tipos, key=f"clips_tipos_{match_name}")
        equipo = st.segmented_control(
            "Equipo", ["todos", "home", "away"], default="todos", key=f"clips_equipo_{match_name}",
            format_func=lambda x: "Ambos equipos" if x == "todos" else TEAM_LABELS.get(x, x))
    filtrados = clips[clips["tipo"].isin(elegidos or [])]
    if equipo not in (None, "todos"):
        # Las paradas no son de un equipo: quedan solo con "Ambos equipos".
        filtrados = filtrados[filtrados["equipo"] == equipo]
    filtrados = filtrados.reset_index(drop=True)

    pedido = st.session_state.get("_clips_pedido")
    lista = [[r.inicio, r.fin, r.tipo + (f" · {_texto_equipo(r.equipo)}" if isinstance(r.equipo, str) else "")]
             for r in filtrados.itertuples()]
    clips_video = None
    if pedido and lista and pedido["desde"] < len(lista):
        if pedido.get("solo"):
            clips_video = {"id": pedido["id"], "desde": 0, "lista": [lista[pedido["desde"]]]}
        else:
            clips_video = {"id": pedido["id"], "desde": pedido["desde"], "lista": lista}

    with st.container(key="clips_visor"):
        if not match["tracked_video"].exists():
            st.warning("No encontré el video anotado de este partido.")
        else:
            render_video_sincronizado(match["tracked_video"], key=f"clips_video_{match_name}", clips=clips_video)
    if st.session_state.pop("_clips_subir", False):
        st.html("""<script>setTimeout(() => {
            document.querySelector(".st-key-clips_visor")?.scrollIntoView({behavior: "smooth", block: "start"});
        }, 100);</script>""", unsafe_allow_javascript=True)

    if filtrados.empty:
        st.caption("Ningún clip con estos filtros.")
        return

    total = float((filtrados["fin"] - filtrados["inicio"]).sum())
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown(f"**Clips ({len(filtrados)})** · {format_time(total)} en total")
        st.button(f"Reproducir los {len(filtrados)} clips", icon=":material/playlist_play:", type="primary",
                  key="clips_todos", on_click=_reproducir, args=(0, None, False))
    st.caption("«Ver clip» reproduce solo ese; «Seguir desde acá», ese y los siguientes. "
               "Mover el video fuera del clip corta la secuencia.")

    # La tarjeta del último clip pedido, resaltada.
    if pedido and pedido.get("clave"):
        st.html(f"<style>.st-key-clip_{pedido['clave']} {{ border-color: var(--at-lime, #c3ff00) !important; }}</style>")

    filas = list(filtrados.itertuples())
    for i in range(0, len(filas), COLUMNAS):
        columnas = st.columns(COLUMNAS)
        for col, (k, r) in zip(columnas, enumerate(filas[i:i + COLUMNAS], start=i)):
            with col, st.container(border=True, key=f"clip_{r.clave}"):
                st.html(_html_tarjeta(k + 1, len(filas), r))
                with st.container(horizontal=True, gap="small"):
                    st.button("Ver clip", icon=":material/play_arrow:", type="primary", key=f"ver_{r.clave}",
                              on_click=_reproducir, args=(k, r.clave, True))
                    st.button("Seguir desde acá", icon=":material/playlist_play:", key=f"seguir_{r.clave}",
                              on_click=_reproducir, args=(k, r.clave, False),
                              help="Este clip y los siguientes de la lista, uno detrás de otro.")
