"""
API del backend: partidos, posiciones, video, tags y paradas
============================================================
Correr con:
    python3 backend/api/main.py        # http://127.0.0.1:8000 (solo esta laptop)
El resto está en sesion.py (ingreso y permisos), analisis.py (jugadores y
patrones) y club.py (semáforo, plantel y usuarios). También sirve la interfaz,
si está compilada (frontend/dist, con `npm run build`).

El contrato es el OpenAPI que FastAPI arma con los modelos de estos archivos:
http://127.0.0.1:8000/openapi.json (/docs lo muestra, pero necesita internet).

Reglas (ver AGENTS.md): acá se recibe, se valida y se responde; la lógica está
en backend/src/. Todo pide sesión, y los permisos son los del dashboard
(usuarios_repo.PERMISOS). Un partido se identifica por su nombre y tiene que
estar entre los procesados: nunca se arma una ruta con lo que manda el navegador.
"""
import json
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))
from api import analisis, club, sesion  # noqa: E402
from api.sesion import NombrePartido, QuienTaguea, UsuarioActual  # noqa: E402
from src import partidos  # noqa: E402
from src.db import (  # noqa: E402
    eventos_repo,
    partido_repo,
    revision_patrones_repo,
    roster_repo,
    semaforo_repo,
    usuarios_repo,
)
from src.homography.medidas_cancha import medidas_de_df  # noqa: E402


@asynccontextmanager
async def _al_arrancar(_app):
    usuarios_repo.init_usuarios_table()
    eventos_repo.init_db()
    partido_repo.init_partidos_table()
    revision_patrones_repo.init_revision_table()
    roster_repo.init_roster_table()
    semaforo_repo.init_semaforo_tables()
    yield


app = FastAPI(title="Veta Analytics", lifespan=_al_arrancar)
for _modulo in (sesion, analisis, club):
    app.include_router(_modulo.router)


# ── Partidos ────────────────────────────────────────────────
class Tiempo(BaseModel):
    match_name: str
    tiempo: Literal[1, 2] | None   # None: video suelto
    tiene_video: bool


class Partido(BaseModel):
    nombre: str
    tiempos: list[Tiempo]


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


@app.get("/api/partidos", response_model=list[Partido])
def listar_partidos(_usuario: UsuarioActual):
    return [{"nombre": p["nombre"],
             "tiempos": [{**t, "tiene_video": partidos.video_para_ver(t["match_name"]).is_file()} for t in p["tiempos"]]}
            for p in partidos.listar()]


def _posiciones(df: pd.DataFrame, con_marcas: bool) -> dict:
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


@app.get("/api/partidos/{match_name}/posiciones", response_model=Posiciones)
def posiciones(match_name: NombrePartido):
    # Response directa: validar un millón de filas con pydantic tarda más que leerlas.
    datos = _posiciones(pd.read_parquet(partidos.procesados()[match_name]), partidos.video_limpio(match_name).is_file())
    return Response(json.dumps(datos, separators=(",", ":")), media_type="application/json")


@app.get("/api/partidos/{match_name}/video", response_class=FileResponse)
def video(match_name: NombrePartido):
    ruta = partidos.video_para_ver(match_name)
    if not ruta.is_file():
        raise HTTPException(404, "Este partido no tiene video.")
    # FileResponse responde los pedidos por tramo (206), que es lo que permite adelantar.
    return FileResponse(ruta, media_type="video/mp4", headers={"Cache-Control": "no-cache"})


# ── Tags y paradas ──────────────────────────────────────────
Equipo = Literal["home", "away"]
Segundo = Annotated[float, Field(ge=0, le=6 * 3600, allow_inf_nan=False)]


Alcance = Literal["home", "away", "both"]


class TipoNuevo(BaseModel):
    nombre: str = Field(min_length=1, max_length=40)
    emoji: str = Field("", max_length=8)
    alcance: Alcance = Field("both", description="Para qué equipo aparece el botón")


class TipoEvento(TipoNuevo):
    id: int
    # Sin límites de largo: uno creado en el dashboard puede no cumplirlos.
    nombre: str
    emoji: str


class Orden(BaseModel):
    equipo: Literal["home", "away"]
    ids: list[int] = Field(max_length=200)


class EventoNuevo(BaseModel):
    tipo: str
    equipo: Equipo
    t: Segundo = Field(description="Segundo del video en que se apretó el botón")


class Evento(BaseModel):
    id: int
    tipo: str
    equipo: Equipo | None
    t: float
    inicio: float
    fin: float
    autor: str | None
    emoji: str | None


class Parada(BaseModel):
    id: int
    inicio: float
    fin: float | None = Field(description="None: el juego sigue detenido")
    autor: str | None


class Instante(BaseModel):
    t: Segundo


_NOMBRES = {"tag_type": "tipo", "team": "equipo", "time_sec": "t", "inicio_sec": "inicio", "fin_sec": "fin",
            "created_by": "autor"}


def _filas(df: pd.DataFrame) -> list[dict]:
    return df.astype(object).where(df.notna(), None).to_dict("records")


def _publicas(df: pd.DataFrame) -> list[dict]:
    return _filas(df.rename(columns=_NOMBRES))


def _buscar(df: pd.DataFrame, id_: int) -> dict:
    """La fila `id_`, que tiene que ser de este partido."""
    for fila in _filas(df):
        if fila["id"] == id_:
            return fila
    raise HTTPException(404, "Ya no existe. Actualizá la lista.")


def _validar_tipo(tipo: str, *tambien: str) -> None:
    if tipo not in {t["name"] for t in eventos_repo.get_all_event_types()} | set(tambien):
        raise HTTPException(422, f"No existe el tipo de evento «{tipo}».")


def _tipos(equipo: str) -> list[dict]:
    return [{"id": t["id"], "nombre": t["name"], "emoji": t["emoji"], "alcance": t["scope"]}
            for t in eventos_repo.get_event_types_for_team(equipo)]


def _tipo_existente(tipo_id: int) -> None:
    if tipo_id not in {t["id"] for t in eventos_repo.get_all_event_types()}:
        raise HTTPException(404, "Ese botón ya no existe. Actualizá la lista.")


@app.get("/api/tipos-evento", response_model=list[TipoEvento])
def tipos_evento(equipo: Equipo, _usuario: UsuarioActual):
    """Los botones de tagueo de ese equipo, en su orden (el atajo N es el N.º)."""
    return _tipos(equipo)


@app.post("/api/tipos-evento", status_code=204)
def crear_tipo(_usuario: QuienTaguea, tipo: TipoNuevo):
    ok, mensaje = eventos_repo.create_event_type(tipo.nombre, tipo.alcance, tipo.emoji)
    if not ok:
        raise HTTPException(409, mensaje)


@app.put("/api/tipos-evento/orden", status_code=204)
def ordenar_tipos(_usuario: QuienTaguea, orden: Orden):
    nombres = {t["id"]: t["nombre"] for t in _tipos(orden.equipo)}
    if sorted(orden.ids) != sorted(nombres):
        raise HTTPException(409, "Los botones cambiaron mientras los ordenabas. Actualizá la lista.")
    eventos_repo.reorder_event_types(orden.equipo, [nombres[i] for i in orden.ids])


@app.put("/api/tipos-evento/{tipo_id}", status_code=204)
def corregir_tipo(_usuario: QuienTaguea, tipo_id: int, tipo: TipoNuevo):
    _tipo_existente(tipo_id)
    ok, mensaje = eventos_repo.update_event_type(tipo_id, tipo.nombre, tipo.alcance, tipo.emoji)
    if not ok:
        raise HTTPException(409, mensaje)


@app.delete("/api/tipos-evento/{tipo_id}", status_code=204)
def borrar_tipo(_usuario: QuienTaguea, tipo_id: int):
    """Saca el botón. Los eventos ya tagueados quedan."""
    _tipo_existente(tipo_id)
    eventos_repo.delete_event_type(tipo_id)


@app.get("/api/partidos/{match_name}/eventos", response_model=list[Evento])
def eventos(match_name: NombrePartido):
    return _publicas(eventos_repo.get_events(match_name))


@app.post("/api/partidos/{match_name}/eventos", response_model=Evento, status_code=201)
def taguear(usuario: QuienTaguea, match_name: NombrePartido, evento: EventoNuevo):
    _validar_tipo(evento.tipo)
    id_ = eventos_repo.save_event(match_name, evento.tipo, evento.t, evento.equipo, usuario["usuario"])
    df = eventos_repo.get_events(match_name)
    return _publicas(df[df["id"] == id_])[0]


@app.put("/api/partidos/{match_name}/eventos/{evento_id}", response_model=Evento)
def corregir_evento(usuario: QuienTaguea, match_name: NombrePartido, evento_id: int, evento: EventoNuevo):
    antes = _buscar(eventos_repo.get_events(match_name), evento_id)
    _validar_tipo(evento.tipo, antes["tag_type"])   # el tipo que ya tenía puede haberse borrado
    eventos_repo.update_event(match_name, antes, evento.tipo, evento.t, evento.equipo, usuario)
    df = eventos_repo.get_events(match_name)
    return _publicas(df[df["id"] == evento_id])[0]


@app.delete("/api/partidos/{match_name}/eventos/{evento_id}", status_code=204)
def borrar_evento(usuario: QuienTaguea, match_name: NombrePartido, evento_id: int):
    eventos_repo.delete_event(match_name, _buscar(eventos_repo.get_events(match_name), evento_id), usuario)


@app.get("/api/partidos/{match_name}/paradas", response_model=list[Parada])
def paradas(match_name: NombrePartido):
    return _publicas(eventos_repo.get_paradas(match_name))


@app.post("/api/partidos/{match_name}/paradas/alternar", response_model=Parada)
def alternar_parada(usuario: QuienTaguea, match_name: NombrePartido, instante: Instante):
    """El botón "Juego detenido": si no hay una parada abierta la abre; si hay, la cierra."""
    _estado, parada = eventos_repo.alternar_parada(match_name, instante.t, usuario["usuario"])
    df = eventos_repo.get_paradas(match_name)
    return _publicas(df[df["id"] == parada["id"]])[0]


@app.delete("/api/partidos/{match_name}/paradas/{parada_id}", status_code=204)
def borrar_parada(usuario: QuienTaguea, match_name: NombrePartido, parada_id: int):
    eventos_repo.delete_parada(match_name, _buscar(eventos_repo.get_paradas(match_name), parada_id), usuario)


# ── Interfaz ────────────────────────────────────────────────
INTERFAZ = _BACKEND.parent / "frontend" / "dist"


@app.middleware("http")
async def _sin_recursos_externos(request, call_next):
    """El navegador no carga nada de afuera ni deja incrustar el sistema en otra página."""
    respuesta = await call_next(request)
    if request.url.path != "/docs":
        respuesta.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
    return respuesta


if INTERFAZ.is_dir():   # al final: lo que no es de la API es de la interfaz
    app.mount("/", StaticFiles(directory=INTERFAZ, html=True))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
