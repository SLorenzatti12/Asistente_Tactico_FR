"""Las posiciones de un partido, o de una jugada, como las lee el navegador."""
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from src.homography.medidas_cancha import medidas_de_df


class Grupo(BaseModel):
    clase: str
    equipo: Literal["home", "away"] | None


class EnVideo(BaseModel):
    """Dónde está cada fila en la imagen, en píxeles del video."""
    x: list[int]
    pies: list[int]
    alto: list[int]


class Posiciones(BaseModel):
    """Por columnas, para que un partido entero entre en un solo pedido. El
    cuadro `i` está en el segundo `tiempos[i]`, y sus filas van de `desde[i]` a
    `desde[i + 1]` en `track`, `grupo`, `x` e `y`."""
    medidas: dict[str, float | str | None]
    duracion: float
    arqueros: list[int] = Field(description="Tracks de arquero: no cuentan para el bloque del equipo")
    grupos: list[Grupo]
    tiempos: list[float]
    desde: list[int]
    track: list[int]
    grupo: list[int] = Field(description="Índice en `grupos`")
    x: list[int] = Field(description="Centímetros, de arco a arco")
    y: list[int] = Field(description="Centímetros; 0 es la banda lejana, que se dibuja arriba")
    en_video: EnVideo | None = Field(description="None: el video ya trae las cajas grabadas, o el parquet no tiene píxeles")


def armar_posiciones(df: pd.DataFrame, con_marcas: bool) -> dict:
    medidas, attrs = medidas_de_df(df), df.attrs
    duracion = float(df["time_sec"].max()) if len(df) else 0.0
    df = df.dropna(subset=["field_x", "field_y"]).sort_values("frame", kind="stable")
    cuadro = df["frame"].to_numpy()
    inicios = np.flatnonzero(np.r_[len(df) > 0, cuadro[1:] != cuadro[:-1]])
    equipo = df["team"].fillna("").astype(str) if "team" in df else ""
    grupo, grupos = pd.factorize(df["class_name"].astype(str) + "|" + equipo)
    return {
        "medidas": medidas,
        "duracion": duracion,
        "arqueros": [int(i) for i in attrs.get("equipos_info", {}).get("ids_arquero") or []],
        "grupos": [{"clase": g.split("|")[0], "equipo": g.split("|")[1] or None} for g in grupos],
        "tiempos": df["time_sec"].to_numpy()[inicios].tolist(),
        "desde": [*inicios.tolist(), len(df)],
        "track": df["track_id"].astype(int).tolist(),
        "grupo": grupo.tolist(),
        "x": (df["field_x"] * 100).round().astype(int).tolist(),
        "y": (df["field_y"] * 100).round().astype(int).tolist(),
        "en_video": {k: v.round().astype(int).tolist() for k, v in
                     (("x", df["cx"]), ("pies", df["feet_y"]), ("alto", df["feet_y"] - df["y1"]))}
                    if con_marcas and {"cx", "feet_y", "y1"} <= set(df) else None,
    }
