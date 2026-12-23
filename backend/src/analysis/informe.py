"""
Informe del partido: lo que se puede afirmar de un tiempo
=========================================================
Números para un texto que lee el cuerpo técnico, así que solo entra lo que se
sostiene (medido sobre los dos tiempos de Sportivo – Crecer, 22/12/2026; ver
decisiones.md, "Informe del partido"):

- El bloque se mide con MIN_VISTOS jugadores de campo o más a la vista. Sacando
  jugadores al azar de instantes con 10, la profundidad queda en 96 % con 8, en
  89 % con 7 y en 76 % con 5.
- No se informa el área: con 7 vistos ya queda en 71 %.
- El centro del bloque aguanta más que el largo. Con MIN_VISTOS_CENTRO a la
  vista, el de un minuto entero se corre 0,5 m (mediana) y 1,3 m (percentil 90).
- Va minuto a minuto y no como promedio del tiempo: entre los minutos pares y
  los impares de un mismo tiempo, ese promedio cambia hasta 9 m.
- El juego detenido no cuenta: ahí el bloque se arma distinto.
"""
import numpy as np
import pandas as pd

from src.analysis.bloque import jugadores_de_campo, posiciones
from src.analysis.estado_juego import detectar_juego_detenido
from src.analysis.lados import lado_del_video
from src.homography.medidas_cancha import medidas_de_df
from src.homography.tramos_validos import filtrar_tramos_no_validos

MIN_VISTOS = 8
MIN_VISTOS_CENTRO = 6
MIN_EN_MINUTO_SEG = 10
MAPA_COLUMNAS, MAPA_FILAS = 20, 15   # celdas de unos 5 m
MIN_MEDIDO_SEG = 60      # menos que esto no representa un tiempo: no se informa el bloque
VENTANA_SEG = 15         # un estiramiento se informa si se sostiene; la mediana ignora los cuadros sueltos malos
MIN_EN_VENTANA_SEG = 10


def _campo_por_segundo(df: pd.DataFrame) -> pd.DataFrame:
    """Los jugadores de campo en el primer cuadro de cada segundo, con la columna `segundo`."""
    segundo = df["time_sec"].astype(int)
    primero = df[df["frame"] == df.groupby(segundo)["frame"].transform("min")]
    campo = jugadores_de_campo(primero).dropna(subset=["field_x", "field_y", "team"])
    return campo.assign(segundo=campo["time_sec"].astype(int))


def _bloque_por_segundo(campo: pd.DataFrame) -> pd.DataFrame:
    """Por segundo y equipo: a cuántos se ve, el centro del bloque y sus bordes."""
    filas = []
    for (s, equipo), g in campo.groupby(["segundo", "team"]):
        if len(g) >= MIN_VISTOS_CENTRO:
            pos = posiciones(g)
            (x0, y0), (x1, y1), (x, y) = pos.min(axis=0), pos.max(axis=0), pos.mean(axis=0)
            filas.append((s, equipo, len(g), x, y, x0, x1, y0, y1))
    return pd.DataFrame(filas, columns=["segundo", "team", "n", "x", "y", "x0", "x1", "y0", "y1"])


def _por_minuto(medido: pd.DataFrame, minutos: int) -> list[dict]:
    """Dónde estuvo cada bloque en cada minuto (medianas); None si no se lo vio lo suficiente."""
    def resumir(g: pd.DataFrame, columnas: list[str]) -> list[float] | None:
        return g[columnas].median().round(1).tolist() if len(g) >= MIN_EN_MINUTO_SEG else None

    salida = [{"home": None, "away": None} for _ in range(minutos)]
    for (minuto, equipo), g in medido.groupby([medido["segundo"] // 60, "team"]):
        if centro := resumir(g, ["x", "y"]):
            salida[minuto][equipo] = {"centro": centro, "caja": resumir(g[g["n"] >= MIN_VISTOS], ["x0", "x1", "y0", "y1"])}
    return salida


def _mapa(campo: pd.DataFrame, largo: float, ancho: float) -> list[float]:
    """Qué parte del tiempo estuvo el equipo en cada celda, por filas; la celda más ocupada vale 1."""
    celdas, _, _ = np.histogram2d(campo["field_y"], campo["field_x"], [MAPA_FILAS, MAPA_COLUMNAS], [[0, ancho], [0, largo]])
    v = np.pad(celdas, 1, mode="edge")   # suaviza con las de al lado: una celda sola es ruido
    v = v[:-2] + 2 * v[1:-1] + v[2:]
    v = v[:, :-2] + 2 * v[:, 1:-1] + v[:, 2:]
    return (v / max(v.max(), 1)).round(3).ravel().tolist()


def _mas_estirado(profundidad: pd.Series) -> list[dict]:
    """Dónde empieza la ventana con el bloque más largo, si hay alguna medida.
    `profundidad`: por segundo, sin huecos (NaN donde no se midió)."""
    mediana = profundidad.rolling(VENTANA_SEG, min_periods=MIN_EN_VENTANA_SEG).median().dropna()
    if mediana.empty:
        return []
    fin = mediana.idxmax()
    return [{"inicio": float(max(0, fin - VENTANA_SEG + 1)), "profundidad": float(mediana[fin])}]


def medir_tiempo(df: pd.DataFrame, paradas: tuple = ()) -> dict:
    """`paradas`: las tagueadas, ((inicio, fin), ...). Si no hay, el juego detenido se estima por el movimiento.

    `minutos` y `mapa` van girados para que el local ataque siempre hacia la derecha, así se comparan los dos tiempos."""
    duracion = float(df["time_sec"].max()) if len(df) else 0.0
    detenido = list(paradas) or list(detectar_juego_detenido(df)[["inicio", "fin"]].itertuples(index=False, name=None))
    medidas = medidas_de_df(df)
    largo, ancho = medidas["largo"], medidas["ancho"]
    lado = lado_del_video(df)
    salida = {"duracion": duracion, "medidas": medidas, "local_ataca": -lado or None, "bloque": [], "estirado": [], "minutos": [], "mapa": [],
              "detenido": {"fuente": "tagueado" if paradas else "estimado", "tramos": [(float(a), float(b)) for a, b in detenido]}}
    if "team" not in df or df["team"].dropna().empty:
        return salida
    validas = filtrar_tramos_no_validos(df)
    en_juego = {s for s in validas["time_sec"].astype(int).unique() if not any(a <= s < b for a, b in detenido)}
    campo = _campo_por_segundo(validas)
    campo = campo[campo["segundo"].isin(en_juego)]
    if lado > 0:
        campo = campo.assign(field_x=largo - campo["field_x"], field_y=ancho - campo["field_y"])
    medido = _bloque_por_segundo(campo)
    if lado:
        salida["minutos"] = _por_minuto(medido, int(duracion // 60) + 1)
    for equipo in ("home", "away"):
        suyo = medido[(medido["team"] == equipo) & (medido["n"] >= MIN_VISTOS)].set_index("segundo")
        profundidad, amplitud = suyo["x1"] - suyo["x0"], suyo["y1"] - suyo["y0"]
        alcanza = len(suyo) >= MIN_MEDIDO_SEG
        salida["bloque"].append({
            "equipo": equipo, "medido": len(suyo) / max(1, len(en_juego)),
            "profundidad": float(profundidad.median()) if alcanza else None,
            "amplitud": float(amplitud.median()) if alcanza else None})
        if alcanza:
            sin_huecos = profundidad.reindex(range(int(duracion) + 1))
            salida["estirado"] += [{"equipo": equipo, **e} for e in _mas_estirado(sin_huecos)]
        de_campo = campo[campo["team"] == equipo]
        if lado and len(de_campo):
            en_rival = de_campo["field_x"] > largo / 2 if equipo == "home" else de_campo["field_x"] < largo / 2
            salida["mapa"].append({"equipo": equipo, "celdas": _mapa(de_campo, largo, ancho), "en_campo_rival": float(en_rival.mean())})
    return salida
