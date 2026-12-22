"""
Bloque de un equipo en un instante
==================================
Amplitud, profundidad, área y dispersión de los jugadores de campo. Lo usan el
mapa del dashboard y el informe; la interfaz nueva hace las mismas cuentas en
frontend/src/lib/bloque.ts (tests/bloque.json prueba las dos).
"""
import numpy as np
import pandas as pd

# Umbral del test de outliers de Iglewicz-Hoaglin sobre el z-score robusto.
_MAD_Z_THRESHOLD = 3.5


def jugadores_de_campo(frame_df: pd.DataFrame) -> pd.DataFrame:
    """Filtra solo jugadores (excluye pelota, árbitro, etc.), y los arqueros
    que el detector vio como `player` en ese cuadro (equipos_info["ids_arquero"]
    del parquet): si no, el bloque se estira hasta el arco."""
    if "class_name" in frame_df.columns:
        jugadores = frame_df[frame_df["class_name"] == "player"]
        ids_arquero = frame_df.attrs.get("equipos_info", {}).get("ids_arquero")
        return jugadores[~jugadores["track_id"].isin(ids_arquero)] if ids_arquero else jugadores
    return frame_df


def _inlier_mask(values: np.ndarray, threshold: float = _MAD_Z_THRESHOLD) -> np.ndarray:
    """
    Máscara de inliers por MAD (Iglewicz-Hoaglin). Marca como outlier lo que
    tenga |z_robusto| > threshold, con z = 0.6745·(x − mediana) / MAD.
    Sirve para descartar detecciones imposibles (homografía que dispara un
    punto fuera de la cancha) sin tocar formaciones reales.
    """
    med = np.median(values)
    mad = np.median(np.abs(values - med))
    if mad == 0:  # todos iguales: nada que descartar
        return np.ones(len(values), dtype=bool)
    z = 0.6745 * (values - med) / mad
    return np.abs(z) <= threshold


def limpiar(players_df: pd.DataFrame) -> np.ndarray:
    """
    Posiciones (Nx2) del bloque sin NaN ni outliers groseros. Si el filtro de
    outliers dejara menos de 2 jugadores, se prefiere conservar todo (no vale
    la pena "limpiar" hasta romper la métrica).
    """
    pos = players_df[["field_x", "field_y"]].dropna().to_numpy(dtype=float)
    if len(pos) < 2:
        return pos
    keep = _inlier_mask(pos[:, 0]) & _inlier_mask(pos[:, 1])
    return pos[keep] if keep.sum() >= 2 else pos


def envolvente(points: np.ndarray) -> np.ndarray:
    """
    Envolvente convexa (monotone chain de Andrew), vértices ordenados en Kx2.
    Devuelve un array vacío si hay menos de 3 puntos no colineales.
    """
    pts = np.unique(points, axis=0)
    if len(pts) < 3:
        return np.empty((0, 2))
    pts = pts[np.lexsort((pts[:, 1], pts[:, 0]))]

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in pts[::-1]:
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)

    hull = np.array(lower[:-1] + upper[:-1])
    return hull if len(hull) >= 3 else np.empty((0, 2))


def _polygon_area(polygon: np.ndarray) -> float:
    """Área de un polígono por la fórmula del zapatero (shoelace)."""
    if len(polygon) < 3:
        return 0.0
    x, y = polygon[:, 0], polygon[:, 1]
    return float(0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def medir_bloque(players_df: pd.DataFrame) -> dict | None:
    """
    Métricas del bloque a partir de field_x/field_y.
      - amplitud    : ancho del bloque, rango de field_y (eje 68m)
      - profundidad : largo del bloque, rango de field_x (eje 105m)
      - area        : superficie de la envolvente convexa (m²) — ocupación real
      - dispersion  : stretch index, distancia media al centroide (m)
      - cx, cy      : centroide del bloque
      - n           : jugadores usados (después de limpiar outliers)
    Devuelve None si hay menos de 2 jugadores (no hay bloque que medir).
    """
    pos = limpiar(players_df)
    if len(pos) < 2:
        return None

    x, y = pos[:, 0], pos[:, 1]
    cx, cy = float(x.mean()), float(y.mean())
    hull = envolvente(pos)
    return {
        "amplitud": float(y.max() - y.min()),
        "profundidad": float(x.max() - x.min()),
        "area": _polygon_area(hull),
        "dispersion": float(np.mean(np.hypot(x - cx, y - cy))),
        "cx": cx,
        "cy": cy,
        "n": int(len(pos)),
    }
