"""
Momentos para revisar de un partido
===================================
Corre los tres pasos de tactical_patterns.py (fases, líneas, patrones) con lo
que el analista tagueó: las pelotas paradas y el juego detenido. Lo usan el
dashboard y la API, que guardan el resultado en caché: tarda ~20 s por tiempo.
"""
import pandas as pd

from src.analysis.tactical_patterns import asignar_lineas, detectar_fases, detectar_patrones
from src.db import eventos_repo


def pelotas_paradas(match_name: str | None) -> tuple:
    """Segundos de los eventos "Pelota parada" tagueados en este video (por
    nombre, sin importar mayúsculas: los tipos de evento son configurables).
    Es lo que usa la excepción por pelota parada, no la detección de pelota."""
    if not match_name:
        return ()
    eventos = eventos_repo.get_events(match_name)
    if eventos.empty:
        return ()
    es_pp = eventos["tag_type"].fillna("").str.strip().str.lower() == "pelota parada"
    # Desde el comienzo del clip del tag (5 s antes de apretar el botón).
    return tuple(sorted(float(t) for t in eventos.loc[es_pp, "inicio_sec"]))


def paradas_tagueadas(match_name: str | None) -> tuple:
    """Las paradas cerradas del botón "Juego detenido" en este video:
    ((inicio, fin), ...). Si hay, los patrones las usan en vez de la
    estimación por el movimiento (ver calcular)."""
    if not match_name:
        return ()
    paradas = eventos_repo.get_paradas(match_name, solo_cerradas=True)
    return tuple((float(a), float(b)) for a, b in zip(paradas["inicio_sec"], paradas["fin_sec"]))


def calcular(df: pd.DataFrame, criterios: dict, pelotas_paradas: tuple = (),
              paradas: tuple = ()) -> tuple[pd.DataFrame, list[str], list[str]]:
    """`paradas`: las tagueadas con el botón "Juego detenido". Si hay, marcan
    el juego detenido en lugar de la estimación por el movimiento
    (estado_juego.py): las vio una persona. Queda anotado en
    attrs["juego_detenido_fuente"] ("tagueado" o "estimado")."""
    if "team" not in df.columns or df["team"].dropna().empty:
        return pd.DataFrame(), [], ["Falta la columna 'team' en el archivo."]
    fases = detectar_fases(df, umbral_avance_ms=criterios["umbral_avance_ms"])
    lineas = asignar_lineas(df)
    juego_detenido = pd.DataFrame(list(paradas), columns=["inicio", "fin"]) if paradas else None
    patrones = detectar_patrones(df, fases, lineas, criterios=criterios, pelotas_paradas=pelotas_paradas,
                                 juego_detenido=juego_detenido)
    patrones.attrs["juego_detenido_fuente"] = "tagueado" if paradas else "estimado"
    return patrones, patrones.attrs.get("patrones_no_evaluados", []), patrones.attrs.get("avisos", [])
