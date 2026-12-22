"""
Estadísticas que muestra la vista Jugadores
===========================================
Junta player_stats.py (números por track) con los candidatos a "mismo jugador"
de tactical_patterns.py. Lo usan el dashboard y la API.

Una fila es un track o un grupo de tracks, no un jugador confirmado: el
seguimiento pierde y reasigna identidades (ver AGENTS.md).
"""
import inspect

import pandas as pd

from src.analysis.player_stats import compute_player_stats, filter_noise, infer_formation_zones
from src.analysis.tactical_patterns import agrupar_candidatos_fusion, detectar_candidatos_fusion

# De la firma, para no repetir el número y que se desincronice.
VENTANA_SUAVIZADO = inspect.signature(compute_player_stats).parameters["ventana_suavizado"].default


def estadisticas(
    df: pd.DataFrame,
    min_frames: int,
    max_speed_ms: float,
    ventana_suavizado: int,
    largo_cancha: float,
) -> pd.DataFrame:
    """
    filter_noise → compute_player_stats → infer_formation_zones, una fila por
    track. `largo_cancha` va como parámetro y no se lee de df.attrs: quien
    guarda el resultado en caché arma la clave con los argumentos.

    Agrega por track el equipo (el más frecuente en sus filas) y el segundo
    en que aparece por primera vez, y el medio del track (t_medio), que es
    a donde lleva "Ver en la Mesa táctica".
    """
    limpio = filter_noise(df, min_frames=min_frames, max_speed_ms=max_speed_ms)
    stats = infer_formation_zones(compute_player_stats(limpio, ventana_suavizado=ventana_suavizado),
                                  largo_cancha=largo_cancha)
    if stats.empty:
        return stats

    stats = stats.copy()
    # infer_formation_zones() clasifica por tercios de cancha, pensado para
    # jugadores de campo. Al arquero lo sacamos de esa lógica: es su propio
    # puesto, no "ataque" o "defensa" según dónde promedie parado.
    stats["zona"] = stats["zona"].astype(object)
    stats.loc[stats["class_name"] == "goalkeeper", "zona"] = "arquero"

    por_track = limpio.groupby("track_id")
    stats["t_inicio"] = stats["track_id"].map(por_track["time_sec"].min())
    # Momento para "Ver en la Mesa táctica": el medio del track y no su
    # comienzo. Un track puede empezar sobre otro jugador y pasarse al suyo
    # en un cruce (track 1078 de sportivo_crop3: 2 s de un jugador de Crecer,
    # 18 s de uno de Sportivo); el medio cae en el tramo que decidió su equipo.
    stats["t_medio"] = stats["track_id"].map((por_track["time_sec"].min() + por_track["time_sec"].max()) / 2)
    if "team" in limpio.columns:
        equipo = por_track["team"].agg(lambda s: s.mode().iat[0] if not s.mode().empty else None)
        stats["equipo"] = stats["track_id"].map(equipo)
        # Grupo de "posiblemente el mismo jugador": cadenas sin ambigüedad de
        # candidatos a fusión (tactical_patterns). Sin `team` no hay candidatos.
        grupos = agrupar_candidatos_fusion(detectar_candidatos_fusion(df), stats["track_id"])
    else:
        stats["equipo"] = None
        grupos = {int(t): [int(t)] for t in stats["track_id"]}
    grupo_de = {t: cabeza for cabeza, cadena in grupos.items() for t in cadena}
    stats["grupo"] = stats["track_id"].map(grupo_de)
    return stats.sort_values("distancia_total_m", ascending=False).reset_index(drop=True)


def agrupar(stats: pd.DataFrame, largo_cancha: float, por_grupo: bool = True) -> pd.DataFrame:
    """
    Una fila por grupo de posibles mismos jugadores (o por track, si
    `por_grupo` es False). Sumas: tiempo en cancha, distancia y frames.
    Velocidad promedio ponderada por tiempo; máxima, la mayor. Posición
    promedio ponderada por frames; el rango de movimiento del grupo se
    aproxima con la envolvente de los rangos de sus tracks. La zona se
    recalcula sobre esa posición, salvo que el grupo sea mayormente arquero.
    """
    stats = stats.copy()
    if not por_grupo:
        stats["grupo"] = stats["track_id"]
    filas = []
    for cabeza, g in stats.groupby("grupo", sort=False):
        g = g.sort_values("t_inicio")
        frames = g["n_frames"].clip(lower=1)
        tiempo = g["tiempo_en_cancha_seg"]
        x = float((g["pos_promedio_x"] * frames).sum() / frames.sum())
        y = float((g["pos_promedio_y"] * frames).sum() / frames.sum())
        arquero = frames[g["class_name"] == "goalkeeper"].sum() > frames.sum() / 2
        filas.append({
            "track_id": int(cabeza),
            "tracks": [int(t) for t in g["track_id"]],
            "class_name": "goalkeeper" if arquero else "player",
            "equipo": g["equipo"].iloc[0],
            "n_frames": int(frames.sum()),
            "t_inicio": float(g["t_inicio"].min()),
            # En un grupo, el medio de su track más largo (el que más pesa).
            "t_ver": float(g.loc[tiempo.idxmax(), "t_medio"]),
            "tiempo_en_cancha_seg": float(tiempo.sum()),
            "distancia_total_m": float(g["distancia_total_m"].sum()),
            "velocidad_max_ms": g["velocidad_max_ms"].max(),
            "velocidad_prom_ms": float((g["velocidad_prom_ms"] * tiempo).sum() / tiempo.sum())
                                 if tiempo.sum() > 0 else float(g["velocidad_prom_ms"].mean()),
            "pos_promedio_x": x,
            "pos_promedio_y": y,
            "rango_x": float((g["pos_promedio_x"] + g["rango_x"] / 2).max() - (g["pos_promedio_x"] - g["rango_x"] / 2).min()),
            "rango_y": float((g["pos_promedio_y"] + g["rango_y"] / 2).max() - (g["pos_promedio_y"] - g["rango_y"] / 2).min()),
        })
    out = infer_formation_zones(pd.DataFrame(filas), largo_cancha=largo_cancha)
    out["zona"] = out["zona"].astype(object)
    out.loc[out["class_name"] == "goalkeeper", "zona"] = "arquero"
    out["etiqueta"] = out["tracks"].map(lambda ts: f"#{ts[0]}" + (f" (+{len(ts) - 1})" if len(ts) > 1 else ""))
    return out.sort_values("distancia_total_m", ascending=False).reset_index(drop=True)
