"""
API del backend — lo que la interfaz necesita para la Mesa táctica
===================================================================
Correr con:
    python3 backend/api/main.py        # http://127.0.0.1:8000 (solo esta laptop)
También sirve la interfaz, si está compilada (frontend/dist, con `npm run build`).

El contrato es el OpenAPI que FastAPI arma con los modelos de este archivo:
http://127.0.0.1:8000/openapi.json (/docs lo muestra, pero necesita internet).

Reglas (ver AGENTS.md): acá se recibe, se valida y se responde; la lógica está
en backend/src/. Todo pide sesión, y los permisos son los del dashboard
(usuarios_repo.PERMISOS). Un partido se identifica por su nombre y tiene que
estar entre los procesados: nunca se arma una ruta con lo que manda el navegador.
"""
import json
import logging
import secrets
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
import pandas as pd
from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))
from src import partidos  # noqa: E402
from src.db import eventos_repo, registro_repo, respaldo, usuarios_repo  # noqa: E402
from src.homography.medidas_cancha import medidas_de_df  # noqa: E402

COOKIE = "veta_sesion"


@asynccontextmanager
async def _al_arrancar(_app):
    usuarios_repo.init_usuarios_table()
    eventos_repo.init_db()
    yield


app = FastAPI(title="Veta Analytics", lifespan=_al_arrancar)


# ── Sesión ──────────────────────────────────────────────────
# shortcut: en memoria, así que al reiniciar la API hay que volver a ingresar; pasar a la base si corre en más de un proceso.
_sesiones: dict[str, dict] = {}   # token → {"usuario_id", "ultima"}


class Credenciales(BaseModel):
    usuario: str = Field(max_length=100)
    contrasena: str = Field(max_length=200)


class Usuario(BaseModel):
    usuario: str
    nombre: str
    rol: Literal["admin", "analyst", "coach", "viewer"]
    funcion: str | None
    permisos: list[str]


def _usuario_publico(u: dict) -> dict:
    return {**u, "permisos": sorted(usuarios_repo.PERMISOS[u["rol"]])}


def usuario_actual(veta_sesion: Annotated[str | None, Cookie()] = None) -> dict:
    """El usuario de la sesión; 401 si no hay, venció o lo desactivaron. Se
    relee de la base en cada pedido, y cada pedido cuenta como actividad."""
    sesion = _sesiones.get(veta_sesion or "")
    usuario = usuarios_repo.obtener(sesion["usuario_id"]) if sesion else None
    if sesion and usuario and usuario["activo"]:
        if time.time() - sesion["ultima"] <= usuarios_repo.INACTIVIDAD_MAX_MIN * 60:
            sesion["ultima"] = time.time()
            return usuario
        registro_repo.registrar("sesion_vencida", usuario, objetivo=usuario["usuario"],
                                detalle=f"{usuarios_repo.INACTIVIDAD_MAX_MIN} min sin actividad")
    _sesiones.pop(veta_sesion or "", None)
    raise HTTPException(401, "Ingresá para continuar.")


def _con_permiso(permiso: str):
    def verificar(usuario: Annotated[dict, Depends(usuario_actual)]) -> dict:
        if not usuarios_repo.puede(usuario["rol"], permiso):
            raise HTTPException(403, "Tu rol no puede hacer esto.")
        return usuario
    return verificar


QuienTaguea = Annotated[dict, Depends(_con_permiso("taguear"))]


@app.post("/api/sesion", response_model=Usuario)
def ingresar(credenciales: Credenciales, response: Response):
    try:
        usuario = usuarios_repo.verificar(credenciales.usuario, credenciales.contrasena)
    except usuarios_repo.IngresoBloqueado as e:
        raise HTTPException(429, str(e)) from None
    if usuario is None:
        raise HTTPException(401, "Usuario o contraseña incorrectos, o el usuario está desactivado.")
    try:
        respaldo.respaldo_si_corresponde()
    except Exception:  # noqa: BLE001 — un respaldo fallido no puede dejar afuera al usuario
        logging.getLogger("uvicorn.error").exception("No se pudo hacer el respaldo diario de la base")
    token = secrets.token_urlsafe(32)
    _sesiones[token] = {"usuario_id": usuario["id"], "ultima": time.time()}
    # Sin `secure`: es http en la propia laptop. SameSite evita que otra página use la sesión.
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict")
    return _usuario_publico(usuario)


@app.get("/api/sesion", response_model=Usuario)
def quien_soy(usuario: Annotated[dict, Depends(usuario_actual)]):
    return _usuario_publico(usuario)


@app.delete("/api/sesion", status_code=204)
def salir(usuario: Annotated[dict, Depends(usuario_actual)], response: Response,
          veta_sesion: Annotated[str | None, Cookie()] = None):
    _sesiones.pop(veta_sesion, None)
    registro_repo.registrar("salida", usuario, objetivo=usuario["usuario"])
    response.delete_cookie(COOKIE)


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


def _partido(match_name: str, _usuario: Annotated[dict, Depends(usuario_actual)]) -> str:
    if match_name not in partidos.procesados():
        raise HTTPException(404, "Ese partido no está procesado.")
    return match_name


NombrePartido = Annotated[str, Depends(_partido)]


@app.get("/api/partidos", response_model=list[Partido])
def listar_partidos(_usuario: Annotated[dict, Depends(usuario_actual)]):
    return [{"nombre": p["nombre"],
             "tiempos": [{**t, "tiene_video": partidos.video_anotado(t["match_name"]).is_file()} for t in p["tiempos"]]}
            for p in partidos.listar()]


def _posiciones(df: pd.DataFrame) -> dict:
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
    }


@app.get("/api/partidos/{match_name}/posiciones", response_model=Posiciones)
def posiciones(match_name: NombrePartido):
    # Response directa: validar un millón de filas con pydantic tarda más que leerlas.
    datos = _posiciones(pd.read_parquet(partidos.procesados()[match_name]))
    return Response(json.dumps(datos, separators=(",", ":")), media_type="application/json")


@app.get("/api/partidos/{match_name}/video", response_class=FileResponse)
def video(match_name: NombrePartido):
    ruta = partidos.video_anotado(match_name)
    if not ruta.is_file():
        raise HTTPException(404, "Este partido no tiene video anotado.")
    # FileResponse responde los pedidos por tramo (206), que es lo que permite adelantar.
    return FileResponse(ruta, media_type="video/mp4", headers={"Cache-Control": "no-cache"})


# ── Tags y paradas ──────────────────────────────────────────
Equipo = Literal["home", "away"]
Segundo = Annotated[float, Field(ge=0, le=6 * 3600, allow_inf_nan=False)]


class TipoEvento(BaseModel):
    nombre: str
    emoji: str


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


@app.get("/api/tipos-evento", response_model=list[TipoEvento])
def tipos_evento(equipo: Equipo, _usuario: Annotated[dict, Depends(usuario_actual)]):
    """Los botones de tagueo de ese equipo, en su orden (el atajo N es el N.º)."""
    return [{"nombre": t["name"], "emoji": t["emoji"]} for t in eventos_repo.get_event_types_for_team(equipo)]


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
