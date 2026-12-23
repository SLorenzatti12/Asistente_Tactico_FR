"""Cargar un partido: subir el video, elegir la franja, marcar la cancha y seguir el avance."""
from typing import Annotated, Literal

import cv2
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from api.sesion import con_permiso
from src import procesamiento
from src.db import estadio_repo, partido_repo, registro_repo

router = APIRouter()
QuienCarga = Annotated[dict, Depends(con_permiso("gestionar_partido"))]
Segundo = Annotated[float, Field(ge=0, le=6 * 3600, allow_inf_nan=False)]
Pixel = Annotated[float, Field(ge=-10_000, le=20_000, allow_inf_nan=False)]


class Estadio(BaseModel):
    id: int
    nombre: str
    largo: float
    ancho: float


class EstadioNuevo(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)
    largo: float = Field(ge=80, le=130, description="Metros, de arco a arco")
    ancho: float = Field(ge=40, le=100, description="Metros, de lateral a lateral")


class Tramo(BaseModel):
    desde: float
    hasta: float
    corregible: bool


class Carga(BaseModel):
    nombre: str
    partido: str
    tiempo: Literal[1, 2]
    duracion: float
    estado: Literal["encuadre", "en_cola", "procesando", "cancha", "detenido", "listo"]
    paso: Literal["recortar", "detectar", "calibrar", "ubicar", "equipos"] | None
    porcentaje: int | None
    faltan: int | None = Field(description="Segundos que le quedan al paso, a este ritmo")
    cancha_marcada: bool
    error: str | None
    sin_calibrar: list[Tramo] = Field(description="Tramos en que la cámara se movió: no entran en el análisis")


class Cargas(BaseModel):
    impedimento: str | None = Field(description="Por qué esta computadora no puede procesar videos")
    cargas: list[Carga]


class Encuadre(BaseModel):
    """Alto de la imagen que ocupa la cancha, en píxeles del video."""
    arriba: int = Field(ge=0, le=10_000)
    abajo: int = Field(ge=0, le=10_000)


class EncuadreSugerido(Encuadre):
    ancho: int
    alto: int


class Punto(BaseModel):
    nombre: str = Field(max_length=40)
    x: Pixel
    y: Pixel


class PuntosMarcados(BaseModel):
    t: Segundo
    puntos: list[Punto] = Field(max_length=40)


class Cancha(PuntosMarcados):
    ancho: int = Field(description="De la imagen, en píxeles")
    alto: int
    minimo: int = Field(description="Cuántos puntos hacen falta")
    medidas: dict[str, float | str | None]
    referencias: dict[str, tuple[float, float]] = Field(description="Dónde está cada punto en la cancha, en metros")


class CanchaNueva(PuntosMarcados):
    revisada: bool = Field(description="Quien la marcó miró que las líneas calcen, aunque el control no dé bien")


class Prueba(BaseModel):
    veredicto: Literal["ok", "revisar", "no_verificable"]
    error: float | None = Field(description="Metros, contra las líneas que se ven en la imagen")
    corridas: dict[str, float] = Field(description="Líneas que se ven en otro lado, y a cuántos metros")
    verificadas: list[str]
    lineas: dict[str, list[list[tuple[float, float]]]] = Field(description="Cada línea sobre la imagen, en tramos")
    corrimiento: dict[str, float] = Field(description="Metros que cada punto no coincide con los demás")


class PruebaTramo(Prueba):
    t: float = Field(description="El momento que se muestra")


class TramoNuevo(BaseModel):
    desde: Segundo
    revisada: bool


def _carga(nombre: str, _usuario: QuienCarga) -> str:
    if nombre not in procesamiento.nombres():
        raise HTTPException(404, "Ese video no está cargado.")
    return nombre


NombreCarga = Annotated[str, Depends(_carga)]


def _publica(nombre: str) -> dict:
    lugar = partido_repo.get_tiempo(nombre) or {"partido": nombre, "tiempo": 1}
    return {**procesamiento.estado(nombre), "partido": lugar["partido"], "tiempo": lugar["tiempo"]}


def _o_409(funcion, *args):
    try:
        return funcion(*args)
    except procesamiento.NoSePuede as e:
        raise HTTPException(409, str(e)) from None


@router.get("/api/estadios", response_model=list[Estadio])
def estadios(_usuario: QuienCarga):
    return [{"id": e["id"], "nombre": e["nombre"], "largo": e["largo_m"], "ancho": e["ancho_m"]} for e in estadio_repo.list_estadios()]


@router.post("/api/estadios", response_model=Estadio, status_code=201)
def crear_estadio(usuario: QuienCarga, estadio: EstadioNuevo):
    nombre = estadio.nombre.strip()
    if not nombre or estadio_repo.get_estadio(nombre):   # corregir uno que ya se usó cambia partidos ya calibrados: va por consola
        raise HTTPException(409, "Ya hay un estadio con ese nombre." if nombre else "Escribí el nombre del estadio.")
    id_ = estadio_repo.upsert_estadio(nombre, estadio.largo, estadio.ancho)
    registro_repo.registrar("estadio_creado", usuario, objetivo=nombre, detalle=f"{estadio.largo:g} × {estadio.ancho:g} m")
    return {"id": id_, "nombre": nombre, "largo": estadio.largo, "ancho": estadio.ancho}


@router.get("/api/cargas", response_model=Cargas)
def cargas(_usuario: QuienCarga):
    return {"impedimento": procesamiento.impedimento(), "cargas": [_publica(n) for n in procesamiento.nombres()]}


@router.put("/api/cargas", response_model=Carga, status_code=201)
async def subir(usuario: QuienCarga, pedido: Request, partido: Annotated[str, Query(min_length=1, max_length=80)],
                tiempo: Literal["1", "2"], estadio: int, archivo: Annotated[str, Query(max_length=300)]):
    """El cuerpo es el video tal cual, para no tenerlo entero en memoria."""
    partido = partido.strip()
    if motivo := procesamiento.impedimento():
        raise HTTPException(409, motivo)
    if not partido or estadio not in [e["id"] for e in estadio_repo.list_estadios()]:
        raise HTTPException(409, "Falta el nombre del partido o el estadio.")
    pesa = pedido.headers.get("content-length", "")
    nombre, destino = _o_409(procesamiento.preparar, partido, int(tiempo), archivo, int(pesa) if pesa.isdigit() else None)
    try:
        with open(destino, "xb") as f:   # x: dos subidas a la vez no se pisan
            async for trozo in pedido.stream():
                f.write(trozo)
    except FileExistsError:
        raise HTTPException(409, "Ese video ya se está subiendo.") from None
    except BaseException:   # se cortó la subida o se llenó el disco
        destino.unlink(missing_ok=True)
        raise
    _o_409(procesamiento.registrar, nombre, destino, partido, int(tiempo), estadio)
    registro_repo.registrar("video_cargado", usuario, objetivo=partido, detalle=f"tiempo {tiempo}")
    return _publica(nombre)


@router.delete("/api/cargas/{nombre}", status_code=204)
def quitar(usuario: QuienCarga, nombre: NombreCarga):
    objetivo = _publica(nombre)
    _o_409(procesamiento.quitar, nombre)
    registro_repo.registrar("video_quitado", usuario, objetivo=objetivo["partido"], detalle=f"tiempo {objetivo['tiempo']}")


@router.post("/api/cargas/{nombre}/continuar", response_model=Carga)
def continuar(nombre: NombreCarga):
    procesamiento.encolar(nombre)
    return _publica(nombre)


@router.get("/api/cargas/{nombre}/cuadro", response_class=Response)
def cuadro(nombre: NombreCarga, t: Annotated[float, Query(ge=0, le=6 * 3600)]):
    imagen, _ = _o_409(procesamiento.leer_cuadro, nombre, t)
    return Response(cv2.imencode(".jpg", imagen, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes(), media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=600"})


@router.get("/api/cargas/{nombre}/encuadre", response_model=EncuadreSugerido)
def encuadre(nombre: NombreCarga):
    ficha, (arriba, abajo) = procesamiento.leer_ficha(nombre), procesamiento.franja_sugerida(nombre)
    return {"arriba": arriba, "abajo": abajo, "ancho": ficha["ancho"], "alto": ficha["alto"]}


@router.put("/api/cargas/{nombre}/encuadre", response_model=Carga)
def elegir_encuadre(nombre: NombreCarga, franja: Encuadre):
    _o_409(procesamiento.elegir_franja, nombre, franja.arriba, franja.abajo)
    return _publica(nombre)


@router.get("/api/cargas/{nombre}/cancha", response_model=Cancha)
def cancha(nombre: NombreCarga):
    return procesamiento.cancha(nombre)


@router.get("/api/cargas/{nombre}/cancha/otro-tiempo", response_model=PuntosMarcados)
def cancha_del_otro_tiempo(nombre: NombreCarga):
    return _o_409(procesamiento.cancha_del_otro_tiempo, nombre)


@router.post("/api/cargas/{nombre}/cancha/prueba", response_model=Prueba)
def probar_cancha(nombre: NombreCarga, marcados: PuntosMarcados):
    return _o_409(procesamiento.probar_cancha, nombre, marcados.t, [p.model_dump() for p in marcados.puntos])


@router.put("/api/cargas/{nombre}/cancha", response_model=Carga)
def guardar_cancha(usuario: QuienCarga, nombre: NombreCarga, marcada: CanchaNueva):
    _o_409(procesamiento.guardar_cancha, nombre, marcada.t, [p.model_dump() for p in marcada.puntos], marcada.revisada, usuario["usuario"])
    carga = _publica(nombre)
    registro_repo.registrar("cancha_marcada", usuario, objetivo=carga["partido"], detalle=f"tiempo {carga['tiempo']}, {len(marcada.puntos)} puntos")
    return carga


@router.get("/api/cargas/{nombre}/tramo", response_model=PruebaTramo)
def probar_tramo(nombre: NombreCarga, desde: Annotated[float, Query(ge=0, le=6 * 3600)]):
    return _o_409(procesamiento.probar_tramo, nombre, desde)


@router.put("/api/cargas/{nombre}/tramo", response_model=Carga)
def corregir_tramo(usuario: QuienCarga, nombre: NombreCarga, tramo: TramoNuevo):
    _o_409(procesamiento.corregir_tramo, nombre, tramo.desde, tramo.revisada)
    carga = _publica(nombre)
    registro_repo.registrar("cancha_marcada", usuario, objetivo=carga["partido"], detalle=f"tiempo {carga['tiempo']}, cámara movida desde {tramo.desde:g} s")
    return carga
