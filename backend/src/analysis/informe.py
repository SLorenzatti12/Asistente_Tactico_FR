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
- El juego detenido no cuenta: ahí el bloque se arma distinto.
"""
import pandas as pd

from src.analysis.bloque import jugadores_de_campo, medir_bloque
from src.analysis.estado_juego import detectar_juego_detenido
from src.homography.tramos_validos import filtrar_tramos_no_validos

MIN_VISTOS = 8
MIN_MEDIDO_SEG = 60      # menos que esto no representa un tiempo: no se informa el bloque
VENTANA_SEG = 15         # un estiramiento se informa si se sostiene; la mediana ignora los cuadros sueltos malos
MIN_EN_VENTANA_SEG = 10
SEPARACION_SEG = 60      # para no repetir la misma jugada
MAX_ESTIRADOS = 3


def _bloque_por_segundo(df: pd.DataFrame) -> pd.DataFrame:
    """El primer cuadro de cada segundo: segundo, team, amplitud y profundidad."""
    segundo = df["time_sec"].astype(int)
    primero = df[df["frame"] == df.groupby(segundo)["frame"].transform("min")]
    campo = jugadores_de_campo(primero).dropna(subset=["field_x", "field_y"])
    filas = [{"segundo": s, "team": equipo, **medir_bloque(g)}
             for (s, equipo), g in campo.groupby([campo["time_sec"].astype(int), "team"]) if len(g) >= MIN_VISTOS]
    return pd.DataFrame(filas, columns=["segundo", "team", "amplitud", "profundidad"])


def _mas_estirado(profundidad: pd.Series) -> list[dict]:
    """Las ventanas con el bloque más largo. `profundidad`: por segundo, sin huecos (NaN donde no se midió)."""
    mediana = profundidad.rolling(VENTANA_SEG, min_periods=MIN_EN_VENTANA_SEG).median().dropna()
    elegidas: list[dict] = []
    for fin, valor in mediana.sort_values(ascending=False, kind="stable").items():
        inicio = max(0, fin - VENTANA_SEG + 1)
        if all(abs(inicio - e["inicio"]) >= SEPARACION_SEG for e in elegidas):
            elegidas.append({"inicio": float(inicio), "fin": float(fin + 1), "profundidad": float(valor)})
        if len(elegidas) == MAX_ESTIRADOS:
            break
    return elegidas


def medir_tiempo(df: pd.DataFrame, paradas: tuple = ()) -> dict:
    """`paradas`: las tagueadas, ((inicio, fin), ...). Si no hay, el juego detenido se estima por el movimiento."""
    duracion = float(df["time_sec"].max()) if len(df) else 0.0
    detenido = list(paradas) or list(detectar_juego_detenido(df)[["inicio", "fin"]].itertuples(index=False, name=None))
    salida = {"duracion": duracion, "bloque": [], "estirado": [],
              "detenido": {"fuente": "tagueado" if paradas else "estimado", "veces": len(detenido),
                           "segundos": float(sum(b - a for a, b in detenido))}}
    if "team" not in df or df["team"].dropna().empty:
        return salida
    validas = filtrar_tramos_no_validos(df)
    en_juego = {s for s in validas["time_sec"].astype(int).unique() if not any(a <= s < b for a, b in detenido)}
    medido = _bloque_por_segundo(validas)
    medido = medido[medido["segundo"].isin(en_juego)]
    for equipo in ("home", "away"):
        suyo = medido[medido["team"] == equipo].set_index("segundo")
        alcanza = len(suyo) >= MIN_MEDIDO_SEG
        salida["bloque"].append({
            "equipo": equipo, "medido": len(suyo) / max(1, len(en_juego)),
            "profundidad": float(suyo["profundidad"].median()) if alcanza else None,
            "amplitud": float(suyo["amplitud"].median()) if alcanza else None})
        if alcanza:
            sin_huecos = suyo["profundidad"].reindex(range(int(duracion) + 1))
            salida["estirado"] += [{"equipo": equipo, **e} for e in _mas_estirado(sin_huecos)]
    return salida
