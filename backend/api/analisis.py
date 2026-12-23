"""Jugadores y momentos para revisar: lo calculado sobre las posiciones, con la opinión del cuerpo técnico."""
import threading
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from api.posiciones import Posiciones, armar_posiciones
from api.sesion import NombrePartido, UsuarioActual, con_permiso
from src import partidos
from src.analysis import jugadores as analisis_jugadores
from src.analysis import momentos as analisis_momentos
from src.analysis.informe import VENTANA_SEG, medir_tiempo
from src.analysis.lados import control_entre_tiempos
from src.analysis.player_stats import MAX_SPEED_MS, MIN_FRAMES
from src.analysis.tactical_patterns import CRITERIOS_POR_DEFECTO, CambioDeLadoError, criterios_completos
from src.db import eventos_repo, partido_repo
from src.db import revision_patrones_repo as revisiones
from src.homography.medidas_cancha import medidas_de_df

router = APIRouter()
Equipo = Literal["home", "away"]
Veredicto = Literal["util", "correcto", "no_se_ve"]
QuienRevisa = Annotated[dict, Depends(con_permiso("revisar_patrones"))]
PASO_JUGADA_SEG = 0.25   # el navegador une los puntos: más cuadros pesan y no se notan
MAX_TRAMOS = 6   # los que se muestran y se califican de cada momento

# Un cálculo por vez: tardan segundos, y dos pedidos iguales a la vez harían el trabajo dos veces.
_un_calculo = threading.Lock()


def _firma(match_name: str) -> tuple[Path, float]:
    """La fecha del archivo entra en la clave de la caché: si se reprocesa el partido, se recalcula."""
    ruta = partidos.procesados()[match_name]
    return ruta, ruta.stat().st_mtime


# ── Jugadores ───────────────────────────────────────────────
class Jugador(BaseModel):
    id: int = Field(description="El primer número del grupo")
    numeros: list[int] = Field(description="Más de uno: posiblemente la misma persona, sin confirmar")
    equipo: Equipo | None
    zona: Literal["defensa", "mediocampo", "ataque", "arquero"]
    inicio: float
    ver: float = Field(description="Segundo al que conviene ir para verlo")
    tiempo: float
    distancia: float
    vel_max: float | None = Field(description="m/s; None si estuvo muy poco para medirla")
    vel_prom: float | None
    x: float
    y: float
    rango_x: float
    rango_y: float


@lru_cache(maxsize=8)
def _estadisticas(ruta: Path, _fecha: float, min_cuadros: int, vel_max: float, suavizado: int):
    df = pd.read_parquet(ruta)
    largo = medidas_de_df(df)["largo"]
    return analisis_jugadores.estadisticas(df, min_cuadros, vel_max, suavizado, largo), largo


@router.get("/api/partidos/{match_name}/jugadores", response_model=list[Jugador])
def jugadores(match_name: NombrePartido, agrupar: bool = True,
              min_cuadros: Annotated[int, Query(ge=1, le=60)] = MIN_FRAMES,
              vel_max: Annotated[float, Query(ge=5, le=15)] = MAX_SPEED_MS,
              suavizado: Annotated[int, Query(ge=0, le=15)] = analisis_jugadores.VENTANA_SUAVIZADO):
    with _un_calculo:
        stats, largo = _estadisticas(*_firma(match_name), min_cuadros, vel_max, suavizado)
    if stats.empty:
        return []
    tabla = analisis_jugadores.agrupar(stats, largo, agrupar).rename(columns={
        "track_id": "id", "tracks": "numeros", "t_inicio": "inicio", "t_ver": "ver", "tiempo_en_cancha_seg": "tiempo",
        "distancia_total_m": "distancia", "velocidad_max_ms": "vel_max", "velocidad_prom_ms": "vel_prom",
        "pos_promedio_x": "x", "pos_promedio_y": "y"})
    return tabla.astype(object).where(tabla.notna(), None).to_dict("records")


# ── Momentos para revisar ───────────────────────────────────
class Criterios(BaseModel):
    """Los límites son los de las perillas; los valores por defecto, los criterios vigentes."""
    model_config = ConfigDict(extra="forbid")
    umbral_desconexion: float = Field(CRITERIOS_POR_DEFECTO["umbral_desconexion"], ge=0.1, le=1.5)
    proporcion_desconexion: float = Field(CRITERIOS_POR_DEFECTO["proporcion_desconexion"], ge=0.3, le=0.95)
    umbral_no_achica_m: float = Field(CRITERIOS_POR_DEFECTO["umbral_no_achica_m"], ge=1, le=10)
    min_fases_ataque: int = Field(CRITERIOS_POR_DEFECTO["min_fases_ataque"], ge=2, le=8)
    proporcion_no_achica: float = Field(CRITERIOS_POR_DEFECTO["proporcion_no_achica"], ge=0.25, le=0.9)
    umbral_avance_ms: float = Field(CRITERIOS_POR_DEFECTO["umbral_avance_ms"], ge=0.1, le=1)
    ventana_pelota_parada_seg: float = Field(CRITERIOS_POR_DEFECTO["ventana_pelota_parada_seg"], ge=0, le=60)


class Revision(BaseModel):
    veredicto: Veredicto | None
    comentario: str | None = None
    autor: str | None
    fecha: str


class Tramo(BaseModel):
    inicio: float
    fin: float
    revision: Revision | None


class Momento(BaseModel):
    patron: str
    numero: int
    equipo: Equipo
    descripcion: str
    valor: float
    ocurrencias: int
    severidad: float = Field(description="Solo ordena la lista: no predice nada (decisiones.md)")
    mismo_jugador: list[int]
    detenido: float | None = Field(description="Parte de sus tramos con el juego detenido; None si no está marcado")
    tramos: list[Tramo]
    revision: Revision | None


class ControlTiempos(BaseModel):
    ok: bool
    tiempo: Literal[1, 2]
    motivo: str


class Momentos(BaseModel):
    impedimento: str | None = Field(description="Por qué no se pudo calcular; None si se calculó")
    control: ControlTiempos | None = Field(description="Si los equipos cambiaron de lado entre los tiempos")
    momentos: list[Momento]
    no_evaluados: list[str]
    avisos: list[str]
    criterios: Criterios
    detenido_fuente: Literal["tagueado", "estimado"]
    paradas: int
    pelotas_paradas: int


class RevisionNueva(BaseModel):
    patron: str = Field(max_length=60)
    numero: int
    veredicto: Veredicto | None
    comentario: str = Field("", max_length=500)
    criterios: Criterios | None = Field(None, description="Con los que apareció el momento; None: los vigentes")


class RevisionTramo(BaseModel):
    patron: str = Field(max_length=60)
    numero: int
    inicio: float
    veredicto: Veredicto | None
    criterios: Criterios | None = None


class Conteo(BaseModel):
    patron: str
    util: int
    correcto: int
    no_se_ve: int


class Comentario(BaseModel):
    partido: str
    patron: str
    numero: int
    veredicto: Veredicto | None
    comentario: str
    autor: str | None


class Opiniones(BaseModel):
    """Lo que dijo el cuerpo técnico en todos los partidos."""
    momentos: list[Conteo]
    tramos: list[Conteo]
    comentarios: list[Comentario]


@lru_cache(maxsize=24)
def _calculados(ruta: Path, _fecha: float, criterios: tuple, pelotas_paradas: tuple, paradas: tuple):
    df = pd.read_parquet(ruta)
    if "team" not in df or df["team"].dropna().empty:
        return "Este partido todavía no tiene separados los equipos, y sin eso no se pueden buscar momentos."
    try:
        return analisis_momentos.calcular(df, dict(criterios), pelotas_paradas, paradas)
    except CambioDeLadoError:
        return ("El video parece tener los dos tiempos juntos, porque los equipos cambian de lado. "
                "Hay que separarlo en un video por tiempo para poder analizarlo.")


@lru_cache(maxsize=8)
def _control(match_name: str, firma: tuple, _firma_otro: tuple) -> dict | None:
    return control_entre_tiempos(match_name, pd.read_parquet(firma[0]))


def _control_tiempos(match_name: str) -> dict | None:
    otro = partido_repo.otro_tiempo(match_name)
    if otro is None or otro["match_name"] not in partidos.procesados():
        return None
    c = _control(match_name, _firma(match_name), _firma(otro["match_name"]))
    return c and {"ok": c["ok"], "tiempo": c["tiempo_actual"], "motivo": c["motivo"]}


def _calcular(match_name: str, criterios: Criterios | None):
    usados = criterios_completos(criterios.model_dump() if criterios else None)
    # Sin ventana, los tags de pelota parada no cambian nada: que uno nuevo no obligue a recalcular.
    pelotas = analisis_momentos.pelotas_paradas(match_name) if usados["ventana_pelota_parada_seg"] else ()
    with _un_calculo:
        return _calculados(*_firma(match_name), tuple(sorted(usados.items())), pelotas,
                           analisis_momentos.paradas_tagueadas(match_name))


def _revision(fila: dict | None) -> dict | None:
    if fila is None or not (fila["veredicto"] or fila.get("comentario")):
        return None
    return {"veredicto": fila["veredicto"], "comentario": fila.get("comentario"), "autor": fila["created_by"],
            "fecha": fila["created_at"]}


def _momentos(match_name: str, criterios: Criterios | None = None) -> dict:
    control = _control_tiempos(match_name)
    paradas = analisis_momentos.paradas_tagueadas(match_name)
    salida = {"impedimento": None, "control": control, "momentos": [], "no_evaluados": [], "avisos": [],
              "criterios": criterios or Criterios(), "detenido_fuente": "tagueado" if paradas else "estimado",
              "paradas": len(paradas), "pelotas_paradas": len(analisis_momentos.pelotas_paradas(match_name))}
    if control and not control["ok"] and control["tiempo"] == 2:
        return {**salida, "impedimento": "No se buscan momentos en este tiempo hasta resolver esto: "
                                         f"{control['motivo']}."}
    calculado = _calcular(match_name, criterios)
    if isinstance(calculado, str):
        return {**salida, "impedimento": calculado}
    patrones, no_evaluados, avisos = calculado
    vigentes, tramos = revisiones.vigentes(match_name), revisiones.tramos_vigentes(match_name)
    momentos = [{
        "patron": f["patron"], "numero": f["track_id"], "equipo": f["team"], "descripcion": f["descripcion"],
        "valor": f["valor_tecnico"], "ocurrencias": f["n_ocurrencias"], "severidad": f["severidad"],
        "mismo_jugador": list(f["posible_mismo_jugador_que"]),
        "detenido": f["fraccion_juego_detenido"] if f["posible_juego_detenido"] else None,
        "tramos": [{"inicio": a, "fin": b,
                    "revision": _revision(tramos.get(revisiones.clave_tramo(f["patron"], f["track_id"], a)))}
                   for a, b in f["evidencia_seg"][:MAX_TRAMOS]],
        "revision": _revision(vigentes.get((f["patron"], f["track_id"]))),
    } for f in patrones.to_dict("records")]
    return {**salida, "momentos": momentos, "no_evaluados": no_evaluados, "avisos": avisos}


@router.get("/api/partidos/{match_name}/momentos", response_model=Momentos)
def momentos(match_name: NombrePartido):
    return _momentos(match_name)


@router.post("/api/partidos/{match_name}/momentos/probar", response_model=Momentos)
def probar_criterios(_usuario: UsuarioActual, match_name: NombrePartido, criterios: Criterios):
    """Los momentos que saldrían con otros criterios. No guarda nada."""
    return _momentos(match_name, criterios)


def _buscar_momento(match_name: str, patron: str, numero: int, criterios: Criterios | None) -> dict:
    """La medición sale del cálculo del servidor, no de lo que manda el navegador."""
    calculado = _calcular(match_name, criterios)
    for f in [] if isinstance(calculado, str) else calculado[0].to_dict("records"):
        if f["patron"] == patron and f["track_id"] == numero:
            return f
    raise HTTPException(404, "Ese momento ya no aparece. Actualizá la lista.")


@router.put("/api/partidos/{match_name}/momentos/revision", status_code=204)
def revisar(usuario: QuienRevisa, match_name: NombrePartido, r: RevisionNueva):
    momento = _buscar_momento(match_name, r.patron, r.numero, r.criterios)
    revisiones.guardar(match_name, momento, r.veredicto, r.comentario, (r.criterios or Criterios()).model_dump(),
                       usuario["usuario"])


@router.put("/api/partidos/{match_name}/momentos/revision-tramo", status_code=204)
def revisar_tramo(usuario: QuienRevisa, match_name: NombrePartido, r: RevisionTramo):
    momento = _buscar_momento(match_name, r.patron, r.numero, r.criterios)
    clave = revisiones.clave_tramo(r.patron, r.numero, r.inicio)
    for a, b in momento["evidencia_seg"][:MAX_TRAMOS]:
        if revisiones.clave_tramo(r.patron, r.numero, a) == clave:
            revisiones.guardar_tramo(match_name, r.patron, r.numero, a, b, r.veredicto,
                                     (r.criterios or Criterios()).model_dump(), usuario["usuario"])
            return
    raise HTTPException(404, "Ese tramo ya no aparece. Actualizá la lista.")


def _titulo(match_name: str) -> str:
    t = partido_repo.get_tiempo(match_name)
    return f"{t['partido']}, {t['tiempo']}.º tiempo" if t else match_name


@router.get("/api/opiniones", response_model=Opiniones)
def opiniones(_usuario: UsuarioActual):
    return {"momentos": [{"patron": p, **c} for p, c in revisiones.resumen_por_patron().items()],
            "tramos": [{"patron": p, **c} for p, c in revisiones.resumen_tramos_por_patron().items()],
            "comentarios": [{"partido": _titulo(f["match_name"]), "patron": f["patron"], "numero": f["track_id"],
                             "veredicto": f["veredicto"], "comentario": f["comentario"], "autor": f["created_by"]}
                            for f in revisiones.con_comentario(limite=30)]}


# ── Informe del partido ─────────────────────────────────────
class Detenido(BaseModel):
    fuente: Literal["tagueado", "estimado"]
    tramos: list[tuple[float, float]]


class BloqueTipico(BaseModel):
    """Con el juego en marcha y suficientes jugadores a la vista (informe.py)."""
    equipo: Equipo
    medido: float = Field(description="Parte del tiempo de juego en que se pudo medir")
    profundidad: float | None
    amplitud: float | None


class BloqueEnMinuto(BaseModel):
    centro: tuple[float, float]
    caja: tuple[float, float, float, float] | None = Field(description="x mínima y máxima, y mínima y máxima; None si no se vio a casi todo el equipo")


class Minuto(BaseModel):
    """En metros, con el local atacando hacia la derecha."""
    home: BloqueEnMinuto | None
    away: BloqueEnMinuto | None


class Mapa(BaseModel):
    equipo: Equipo
    celdas: list[float] = Field(description="Por filas, de 0 a 1 (la más ocupada), con el local atacando hacia la derecha")
    en_campo_rival: float


class Estirado(BaseModel):
    equipo: Equipo
    inicio: float
    profundidad: float
    jugada: Posiciones


class TagDelInforme(BaseModel):
    tipo: str
    equipo: Equipo | None
    t: float


class MomentoUtil(BaseModel):
    patron: str
    numero: int
    equipo: Equipo | None
    inicios: list[float] = Field(description="Dónde verlo: los tramos útiles o, si no hay, el comienzo del momento")
    comentario: str | None
    jugada: Posiciones = Field(description="Desde el primero de `inicios`")


class InformeTiempo(BaseModel):
    match_name: str
    tiempo: Literal[1, 2] | None
    aviso: str | None = Field(description="Por qué los equipos de este tiempo pueden estar cruzados con los del otro")
    duracion: float
    medidas: dict[str, float | str | None]
    local_ataca: Literal[1, -1] | None = Field(description="En el video: 1 hacia la derecha, -1 hacia la izquierda; None si no se sabe, y entonces no hay `minutos` ni `mapa`")
    detenido: Detenido
    bloque: list[BloqueTipico]
    minutos: list[Minuto]
    mapa: list[Mapa]
    estirado: list[Estirado]
    tags: list[TagDelInforme]
    utiles: list[MomentoUtil]


@lru_cache(maxsize=16)
def _medido(ruta: Path, _fecha: float, paradas: tuple) -> dict:
    return medir_tiempo(pd.read_parquet(ruta), paradas)


@lru_cache(maxsize=16)
def _jugadas(ruta: Path, _fecha: float, inicios: tuple[float, ...]) -> dict[float, dict]:
    """Los segundos que siguen a cada inicio, para repetirlos en el informe sin el video."""
    df = pd.read_parquet(ruta)
    salida = {}
    for t in inicios:
        jugada = df[df["time_sec"].between(t, t + VENTANA_SEG)]
        cuadros = jugada.groupby(jugada["time_sec"] // PASO_JUGADA_SEG)["frame"].transform("min")
        salida[t] = armar_posiciones(jugada[jugada["frame"] == cuadros], con_marcas=False)
    return salida


def _tags(match_name: str) -> list[dict]:
    return [{"tipo": e.tag_type, "equipo": e.team if e.team in ("home", "away") else None, "t": e.time_sec}
            for e in eventos_repo.get_events(match_name).itertuples()]


def _utiles(match_name: str) -> list[dict]:
    """Lo que el cuerpo técnico calificó "Útil": el momento entero o alguno de sus tramos."""
    momentos, tramos = revisiones.vigentes(match_name), revisiones.tramos_vigentes(match_name)
    inicios = {k: [f["t_inicio"]] for k, f in momentos.items() if f["veredicto"] == "util" and f["t_inicio"] is not None}
    con_tramo: dict[tuple, list[float]] = {}
    for (patron, numero, _), f in tramos.items():
        if f["veredicto"] == "util":
            con_tramo.setdefault((patron, numero), []).append(f["t_ini"])
    salida = []
    for (patron, numero), donde in {**inicios, **con_tramo}.items():
        m = momentos.get((patron, numero), {})
        salida.append({"patron": patron, "numero": numero, "equipo": m.get("team"), "inicios": sorted(donde),
                       # El comentario habla del momento entero: si no fue útil, no explica un tramo que sí.
                       "comentario": m.get("comentario") if m.get("veredicto") == "util" else None})
    return sorted(salida, key=lambda u: u["inicios"][0])


@router.get("/api/partidos/{match_name}/informe", response_model=list[InformeTiempo])
def informe(match_name: NombrePartido):
    """Todos los tiempos del partido al que pertenece `match_name`, en orden."""
    propio = partido_repo.get_tiempo(match_name)
    procesados = partidos.procesados()
    tiempos = ([t for t in partido_repo.tiempos_de(propio["partido"]) if t["match_name"] in procesados] if propio
               else [{"match_name": match_name, "tiempo": None}])
    salida = []
    for t in tiempos:
        nombre = t["match_name"]
        control, firma = _control_tiempos(nombre), _firma(nombre)
        medido, utiles = _medido(*firma, analisis_momentos.paradas_tagueadas(nombre)), _utiles(nombre)
        jugadas = _jugadas(*firma, tuple(sorted({e["inicio"] for e in medido["estirado"]} | {u["inicios"][0] for u in utiles})))
        salida.append({**medido, "match_name": nombre, "tiempo": t["tiempo"],
                       "aviso": control["motivo"] if control and not control["ok"] else None,
                       "estirado": [{**e, "jugada": jugadas[e["inicio"]]} for e in medido["estirado"]],
                       "tags": _tags(nombre), "utiles": [{**u, "jugada": jugadas[u["inicios"][0]]} for u in utiles]})
    return salida
