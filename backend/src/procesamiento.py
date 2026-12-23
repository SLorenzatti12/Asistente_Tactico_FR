"""
Procesar un video desde la interfaz: qué falta, y la cola que lo hace
======================================================================
Los pasos son los mismos comandos de consola del README, cada uno en su
proceso: si el detector se cae o se queda sin memoria, la API sigue andando.

    subir → elegir la franja → recortar → detectar ─┐
                               marcar la cancha ────┴→ calibrar → ubicar → equipos

En qué paso está un video se lee de los archivos que dejó cada uno, así que
sobrevive a un reinicio. La cola no: hay que apretar "Continuar". De a un paso
por vez, porque el detector ocupa toda la placa gráfica.
"""
from __future__ import annotations

import importlib.util
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
from itertools import count
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from src import partidos
from src.db import estadio_repo, partido_repo
from src.homography import calibrate
from src.homography.medidas_cancha import completar_medidas
from src.homography.tramos_validos import tramos_no_validos

VIDEOS = partidos.ROOT / "data" / "videos"
CALIBRACION = partidos.ROOT / "data" / "calibracion"
EXTENSIONES = (".mp4", ".mov", ".m4v", ".mkv", ".avi", ".mts")
SKIP = 3   # uno de cada 3 cuadros, como los partidos ya procesados (decisiones.md)
# Con 4 puntos, el mínimo matemático, la cancha queda corrida 2 m o más aunque se
# marquen casi perfectos; con 6, 0,3-0,4 m (medido, decisiones.md).
MIN_PUNTOS = 6
# Cuánto puede moverse la cancha si cada punto está marcado 1 píxel al costado. Más que
# esto quiere decir que los puntos están muy juntos o casi en línea.
MAX_SENSIBILIDAD_M = 1.0
# Una parte más corta que esto con la cámara movida no se ofrece para corregir: suele ser
# alguien acomodándola, y no hay un momento quieto contra el cual comparar.
MIN_TRAMO_S = 15

_candado = threading.RLock()
_cola: list[str] = []              # el primero es el que se está haciendo
_actual: dict = {}                 # {"nombre", "paso", "desde", "proceso"}
_errores: dict[str, str] = {}
_hilo: threading.Thread | None = None


class NoSePuede(ValueError):
    """El mensaje es para quien usa la pantalla."""


# ── Archivos de un video ────────────────────────────────────
def _ficha(nombre: str) -> Path:
    return VIDEOS / f"{nombre}_carga.json"


def leer_ficha(nombre: str) -> dict:
    return json.loads(_ficha(nombre).read_text())


def _guardar_ficha(nombre: str, datos: dict) -> None:
    _ficha(nombre).write_text(json.dumps(datos, indent=2))


def _video(nombre: str) -> Path:
    return VIDEOS / f"{nombre}.mp4"


def _recorte(nombre: str) -> Path:
    return VIDEOS / f"{nombre}_recorte.mp4"


def _puntos(nombre: str) -> Path:
    return CALIBRACION / f"{nombre}_puntos.json"


def _log(nombre: str) -> Path:
    return VIDEOS / f"{nombre}_proceso.log"


def _salida(nombre: str, cual: str) -> Path:
    return partidos.OUTPUTS / f"{nombre}_{cual}"


def nombres() -> list[str]:
    """Los videos cargados desde la interfaz. Los procesados por consola no están: volver
    a marcarles la cancha acá borraría sus tramos (calibrate.py --propagar-tramo)."""
    return sorted(f.name.removesuffix("_carga.json") for f in VIDEOS.glob("*_carga.json"))


# ── Subir ───────────────────────────────────────────────────
def _nombre_libre(partido: str, tiempo: int) -> str:
    plano = unicodedata.normalize("NFKD", partido).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "_", plano).strip("_")[:60] or "partido"
    if base.startswith(partidos.PREFIJO_DEMO.rstrip("_")):   # ese prefijo abre la entrada sin contraseña
        base = f"partido_{base}"
    for i in count(1):
        nombre = f"{base}_t{tiempo}" if i == 1 else f"{base}_{i}_t{tiempo}"
        if not (_ficha(nombre).exists() or _video(nombre).exists() or nombre in partidos.procesados()):
            return nombre


def preparar(partido: str, tiempo: int, archivo: str, bytes_: int | None) -> tuple[str, Path]:
    """Controla que se pueda recibir el video y dice con qué nombre y dónde guardarlo."""
    if tiempo in [t["tiempo"] for t in partido_repo.tiempos_de(partido)]:
        raise NoSePuede("Ese tiempo del partido ya está cargado.")
    extension = Path(archivo).suffix.lower()
    if extension not in EXTENSIONES:
        raise NoSePuede("Ese archivo no parece un video. Sirven MP4 y MOV.")
    VIDEOS.mkdir(parents=True, exist_ok=True)
    # Lo que se sube, su recorte y las dos copias que deja el detector.
    if bytes_ and shutil.disk_usage(VIDEOS).free < bytes_ * 2:
        raise NoSePuede("No alcanza el espacio en el disco: hace falta el doble de lo que pesa el video.")
    nombre = _nombre_libre(partido, tiempo)
    return nombre, VIDEOS / f"{nombre}_original{extension}"


def registrar(nombre: str, original: Path, partido: str, tiempo: int, estadio_id: int) -> None:
    """El video ya está en el disco. Si no se puede leer, lo borra."""
    cap = cv2.VideoCapture(str(original))
    ok, cuadro = cap.read()
    cuadros, fps = cap.get(cv2.CAP_PROP_FRAME_COUNT), cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    if not ok or cuadros < 1 or fps <= 0:
        original.unlink(missing_ok=True)
        raise NoSePuede("No se pudo leer el video. Probá abrirlo en la computadora: puede haberse copiado mal.")
    _guardar_ficha(nombre, {"original": original.name, "alto": cuadro.shape[0], "ancho": cuadro.shape[1],
                            "duracion": round(cuadros / fps, 2), "franja": None})
    partido_repo.set_tiempo(nombre, partido, tiempo)
    estadio_repo.set_match_estadio(nombre, estadio_id)


# ── Qué falta ───────────────────────────────────────────────
def _al_dia(resultado: Path, entrada: Path) -> bool:
    return resultado.is_file() and resultado.stat().st_mtime >= entrada.stat().st_mtime


def siguiente(nombre: str) -> str | None:
    """El próximo paso que se puede hacer sin preguntarle nada a nadie."""
    if leer_ficha(nombre)["franja"] is None:
        return None
    if not _video(nombre).is_file():
        return "recortar"
    matriz, metros = _salida(nombre, "homography.json"), _salida(nombre, "coords_field.parquet")
    if _puntos(nombre).is_file() and not _al_dia(matriz, _puntos(nombre)):
        return "calibrar"
    if not _salida(nombre, "coords.parquet").is_file():
        return "detectar"
    if not matriz.is_file():
        return None
    if not _al_dia(metros, matriz):
        return "ubicar"
    return None if "team" in pq.read_schema(metros).names else "equipos"


def _comando(nombre: str, paso: str) -> list[str]:
    video, src = str(_video(nombre)), partidos.ROOT / "backend" / "src"
    if paso == "recortar":
        ficha = leer_ficha(nombre)
        arriba, abajo = ficha["franja"]
        entero = (arriba, abajo) == (0, ficha["alto"])
        return ["ffmpeg", "-v", "error", "-nostats", "-progress", "pipe:1", "-y", "-i", str(VIDEOS / ficha["original"]), "-map", "0:v:0",
                *(["-c", "copy"] if entero else ["-vf", f"crop=in_w:{abajo - arriba}:0:{arriba}", "-c:v", "libx264", "-preset", "veryfast",
                                                 "-crf", "18", "-pix_fmt", "yuv420p"]),
                "-movflags", "+faststart", str(_recorte(nombre))]
    return [sys.executable, *{
        "detectar": [src / "detection/run_inference.py", video, "--skip", SKIP],
        "calibrar": [src / "homography/calibrate.py", video, "--puntos-archivo", _puntos(nombre)],
        "ubicar": [src / "homography/calibrate.py", video, "--apply", _salida(nombre, "coords.parquet")],
        "equipos": [src / "analysis/team_assignment.py", video, _salida(nombre, "coords_field.parquet")],
    }[paso]]


def _clave_del_detector() -> str | None:
    if clave := os.environ.get("ROBOFLOW_API_KEY"):
        return clave
    try:
        from dotenv import dotenv_values
    except ImportError:
        return None
    return dotenv_values(partidos.ROOT / ".env").get("ROBOFLOW_API_KEY")


def impedimento() -> str | None:
    """Por qué esta computadora no puede procesar videos, o None si puede."""
    if importlib.util.find_spec("inference") is None:
        return "En esta computadora no está instalado el detector de jugadores."
    if not _clave_del_detector():
        return "Falta la clave de Roboflow, que hace falta para bajar el detector de jugadores."
    if not shutil.which("ffmpeg"):
        return "Falta instalar ffmpeg, el programa que recorta los videos."
    return None


# ── La cola ─────────────────────────────────────────────────
def encolar(nombre: str) -> None:
    global _hilo
    with _candado:
        _errores.pop(nombre, None)
        if nombre not in _cola:
            _cola.append(nombre)
        if _hilo is None:
            _hilo = threading.Thread(target=_trabajar, daemon=True)
            _hilo.start()


def _trabajar() -> None:
    global _hilo
    hecho = None
    while True:
        with _candado:
            if not _cola:
                _hilo = None
                return
            nombre = _cola[0]
            try:
                paso = siguiente(nombre)
                if paso and (nombre, paso) == hecho:   # terminó sin dejar su resultado: repetirlo no cambia nada
                    raise RuntimeError(f"«{paso}» terminó sin resultado")
                if paso is None:
                    _cola.pop(0)
                    continue
                _empezar(nombre, paso)
            except Exception:  # noqa: BLE001 — un video con problemas no puede frenar a los demás
                _fallo(nombre)
                hecho = None
                continue
        codigo = _actual["proceso"].wait()
        with _candado:
            hecho = (nombre, _actual["paso"])
            _actual.clear()
            if codigo == 0 and hecho[1] == "recortar":
                _recorte(nombre).replace(_video(nombre))
                (VIDEOS / leer_ficha(nombre)["original"]).unlink()   # la copia subida; el archivo de la persona no se toca
            elif codigo != 0:
                _fallo(nombre)


def _empezar(nombre: str, paso: str) -> None:
    entorno = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    if paso == "detectar":
        if motivo := impedimento():
            raise RuntimeError(motivo)
        entorno["ROBOFLOW_API_KEY"] = _clave_del_detector()
    with open(_log(nombre), "w") as salida:
        proceso = subprocess.Popen([str(c) for c in _comando(nombre, paso)], cwd=partidos.ROOT, env=entorno,
                                   stdin=subprocess.DEVNULL, stdout=salida, stderr=subprocess.STDOUT)
    _actual.update(nombre=nombre, paso=paso, desde=time.time(), proceso=proceso)


def _fallo(nombre: str) -> None:
    detalle = _log(nombre).read_text(errors="replace")[-3000:] if _log(nombre).is_file() else ""
    logging.getLogger("uvicorn.error").error("Falló el procesamiento de %s\n%s", nombre, detalle, exc_info=sys.exc_info()[0] is not None)
    _errores[nombre] = "Se cortó antes de terminar. Probá continuar; si vuelve a pasar, el detalle está en la ventana donde corre el sistema."
    _cola.remove(nombre)


def apagar() -> None:
    """Al cerrar la API: que no quede un proceso suelto escribiendo los mismos archivos."""
    with _candado:
        _cola[1:] = []
        if _actual:
            _actual["proceso"].terminate()


def quitar(nombre: str) -> None:
    """Saca un video que no se terminó de procesar, con todo lo que dejó."""
    if estado(nombre)["estado"] == "listo":
        raise NoSePuede("Este video ya está procesado: no se puede quitar desde acá.")
    with _candado:
        if _actual.get("nombre") == nombre:
            _actual["proceso"].terminate()
        elif nombre in _cola:
            _cola.remove(nombre)
    limite = time.time() + 10
    while nombre in _cola and time.time() < limite:
        time.sleep(0.05)
    with _candado:
        if nombre in _cola:
            raise NoSePuede("Todavía se está deteniendo. Probá de nuevo en unos segundos.")
        original = VIDEOS / leer_ficha(nombre)["original"]
        for f in (original, _video(nombre), _recorte(nombre), _puntos(nombre), _log(nombre),
                  *(_salida(nombre, c) for c in ("coords.parquet", "coords_field.parquet", "tracked.mp4", "limpio.mp4", "homography.json",
                                                 "calibracion_control.png", "estabilidad_camara.json")),
                  _ficha(nombre)):
            f.unlink(missing_ok=True)
        _errores.pop(nombre, None)
        partido_repo.quitar_tiempo(nombre)


def _avance(nombre: str, paso: str, van: float) -> tuple[int | None, int | None]:
    """Porcentaje y segundos que faltan, según la salida del propio comando: ffmpeg da el tiempo; el detector,
    su barra. Del detector se toma su cuenta, y no lo que `van`, que incluye el rato que tarda en arrancar."""
    with open(_log(nombre), "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - 600))
        cola = f.read().decode(errors="replace")
    p = faltan = None
    if paso == "recortar" and (t := re.findall(r"out_time_us=(\d+)", cola)):
        p = min(100, int(int(t[-1]) / 1e4 / leer_ficha(nombre)["duracion"]))
        faltan = round(van * (100 - p) / p) if p else None
    elif paso == "detectar" and (t := re.findall(r"(\d+)%\|[^<]*<([\d:]+)", cola)):
        p = int(t[-1][0])
        faltan = sum(int(x) * 60 ** i for i, x in enumerate(reversed(t[-1][1].split(":"))))
    return p, faltan if p and p >= 2 else None   # antes del 2 % todavía es ruido


def estado(nombre: str) -> dict:
    ficha = leer_ficha(nombre)
    with _candado:
        actual, en_cola, error = dict(_actual), nombre in _cola, _errores.get(nombre)
        falta = siguiente(nombre)
    r = {"nombre": nombre, "duracion": ficha["duracion"], "paso": None, "porcentaje": None, "faltan": None, "error": error,
         "cancha_marcada": _puntos(nombre).is_file(), "sin_calibrar": []}
    if ficha["franja"] is None:
        r["estado"] = "encuadre"
    elif actual.get("nombre") == nombre:
        p, faltan = _avance(nombre, actual["paso"], time.time() - actual["desde"])
        r |= {"estado": "procesando", "paso": actual["paso"], "porcentaje": p, "faltan": faltan}
    elif en_cola:
        r["estado"] = "en_cola"
    elif falta:
        r["estado"] = "detenido"
    elif not r["cancha_marcada"]:
        r["estado"] = "cancha"
    else:
        r["estado"] = "listo"
        r["sin_calibrar"] = _tramos(nombre)
    return r


# ── La franja y la cancha ───────────────────────────────────
def leer_cuadro(nombre: str, t: float) -> tuple[np.ndarray, int]:
    """(imagen, número de cuadro). Mientras no está el recorte, lo recorta del original."""
    ficha, video = leer_ficha(nombre), _video(nombre)
    recortado = video.is_file()
    cap = cv2.VideoCapture(str(video if recortado else VIDEOS / ficha["original"]))
    n = max(0, min(int(t * cap.get(cv2.CAP_PROP_FPS)), int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) - 1))
    cap.set(cv2.CAP_PROP_POS_FRAMES, n)
    ok, imagen = cap.read()
    cap.release()
    if not ok:
        raise NoSePuede("No se pudo leer ese momento del video. Elegí otro.")
    if not recortado and ficha["franja"]:
        imagen = imagen[ficha["franja"][0]:ficha["franja"][1]]
    return imagen, n


def franja_sugerida(nombre: str) -> tuple[int, int]:
    """La del otro tiempo si se filmó con el mismo tamaño; si no, la imagen entera."""
    ficha, otro = leer_ficha(nombre), partido_repo.otro_tiempo(nombre)
    if otro and _ficha(otro["match_name"]).is_file():
        del_otro = leer_ficha(otro["match_name"])
        if del_otro["franja"] and (del_otro["ancho"], del_otro["alto"]) == (ficha["ancho"], ficha["alto"]):
            return tuple(del_otro["franja"])
    return 0, ficha["alto"]


def elegir_franja(nombre: str, arriba: int, abajo: int) -> None:
    ficha = leer_ficha(nombre)
    if ficha["franja"] is not None:
        raise NoSePuede("La franja de este video ya está elegida.")
    arriba, abajo = arriba // 2 * 2, min(abajo, ficha["alto"])   # el formato pide números pares
    abajo -= (abajo - arriba) % 2 if (arriba, abajo) != (0, ficha["alto"]) else 0
    if abajo - arriba < 100:
        raise NoSePuede("La franja es muy angosta: tiene que entrar toda la cancha.")
    _guardar_ficha(nombre, {**ficha, "franja": [arriba, abajo]})
    encolar(nombre)


def medidas(nombre: str) -> dict:
    return completar_medidas((estadio_repo.get_match_estadio(nombre) or {}).get("medidas"))


def cancha(nombre: str) -> dict:
    marcados = json.loads(_puntos(nombre).read_text()) if _puntos(nombre).is_file() else None
    m, ficha = medidas(nombre), leer_ficha(nombre)
    arriba, abajo = ficha["franja"] or (0, ficha["alto"])
    return {"ancho": ficha["ancho"], "alto": abajo - arriba, "minimo": MIN_PUNTOS, "medidas": m, "referencias": calibrate.puntos_referencia(m),
            "t": marcados["t"] if marcados else ficha["duracion"] / 2,
            "puntos": [{"nombre": p["nombre"], "x": p["px"][0], "y": p["px"][1]} for p in marcados["puntos"]] if marcados else []}


def _lineas(H: np.ndarray, m: dict, ajuste: np.ndarray, forma: tuple) -> dict[str, list]:
    """Las líneas de la cancha donde caerían en la imagen, cortadas a lo que está a la vista."""
    a_px = np.linalg.inv(H)
    if (np.r_[ajuste.mean(axis=0), 1] @ a_px.T)[2] < 0:   # el signo que deja la cancha delante de la cámara (ver control_calidad)
        a_px = -a_px
    alto, ancho = forma[:2]
    lineas = {}
    for nombre, polilinea in calibrate._lineas_cancha(m).items():
        muestras = calibrate._muestrear(np.asarray(polilinea, float), calibrate.QC_PASO_MUESTREO_M)
        x, y, w = (np.c_[muestras, np.ones(len(muestras))] @ a_px.T).T
        w = np.where(w > 1e-9, w, np.nan)
        x, y = x / w, y / w
        visible = (x > -ancho * 0.1) & (x < ancho * 1.1) & (y > -alto * 0.2) & (y < alto * 1.2)
        tramos = np.split(np.arange(len(x)), np.flatnonzero(np.diff(visible.astype(int))) + 1)
        lineas[nombre] = [np.c_[x[i], y[i]].round(1).tolist() for i in tramos if visible[i[0]] and len(i) > 1]
    return lineas


def _sensibilidad(en_imagen: np.ndarray, en_cancha: np.ndarray, H: np.ndarray, m: dict, forma: tuple) -> float:
    """Metros que se corre la cancha a la vista con ±1 píxel de error en cada punto (percentil 90 de 40 pruebas)."""
    grilla = np.stack(np.meshgrid(np.arange(1, m["largo"], 3), np.arange(1, m["ancho"], 3)), -1).reshape(1, -1, 2).astype(float)
    px = cv2.perspectiveTransform(grilla, np.linalg.inv(H))
    visible = ((px[0] >= 0) & (px[0] < (forma[1], forma[0]))).all(axis=1)
    if not visible.any():
        return np.inf
    azar, corrimientos = np.random.default_rng(0), []
    for _ in range(40):
        movida, _ = cv2.findHomography(en_imagen + azar.uniform(-1, 1, en_imagen.shape), en_cancha, 0)
        corrimientos.append(np.inf if movida is None else np.median(np.linalg.norm(
            cv2.perspectiveTransform(px[:, visible], movida) - grilla[:, visible], axis=2)))
    return float(np.percentile(corrimientos, 90))


def probar_cancha(nombre: str, t: float, puntos: list[dict]) -> dict:
    """Cómo queda la cancha con estos puntos: las líneas sobre la imagen y el control de calidad de calibrate.py."""
    m = medidas(nombre)
    referencias = calibrate.puntos_referencia(m)
    if len({p["nombre"] for p in puntos}) != len(puntos) or not {p["nombre"] for p in puntos} <= set(referencias):
        raise NoSePuede("Hay un punto repetido o que no existe.")
    if len(puntos) < MIN_PUNTOS:
        raise NoSePuede(f"Hacen falta al menos {MIN_PUNTOS} puntos.")
    en_imagen, en_cancha = np.float32([(p["x"], p["y"]) for p in puntos]), np.float32([referencias[p["nombre"]] for p in puntos])
    imagen, _ = leer_cuadro(nombre, t)
    H, _ = cv2.findHomography(en_imagen, en_cancha, 0)
    if H is None or not abs(np.linalg.det(H)) > 0 or _sensibilidad(en_imagen, en_cancha, H, m, imagen.shape) > MAX_SENSIBILIDAD_M:
        raise NoSePuede("Los puntos están muy juntos o casi en línea. Sumá alguno en otra parte de la cancha.")
    corrimiento = np.linalg.norm(cv2.perspectiveTransform(en_imagen[None], H)[0] - en_cancha, axis=1)
    return {**_control(nombre, imagen, H, en_cancha, m), "corrimiento": {p["nombre"]: round(float(c), 2) for p, c in zip(puntos, corrimiento)}}


def _control(nombre: str, imagen: np.ndarray, H: np.ndarray, en_cancha: np.ndarray, m: dict) -> dict:
    control = calibrate.control_calidad(imagen, H, en_cancha, _salida(nombre, "calibracion_control.png"), m)
    return {"veredicto": control["veredicto"], "error": control["error_mediano_m"],
            "corridas": {n: c["error_mediano_m"] for n, c in control["por_linea"].items()
                         if c.get("corrida") or c["error_mediano_m"] > calibrate.QC_ERROR_LINEA_MAX_M},
            "verificadas": control["lineas_verificadas"], "lineas": _lineas(H, m, en_cancha, imagen.shape)}


def cancha_del_otro_tiempo(nombre: str) -> dict:
    """Los puntos del otro tiempo, llevados a la imagen de este (por si movieron la cámara en el entretiempo)."""
    otro = partido_repo.otro_tiempo(nombre)
    ruta = otro and _salida(otro["match_name"], "homography.json")
    if not ruta or not ruta.is_file():
        raise NoSePuede("El otro tiempo todavía no tiene la cancha marcada.")
    calibracion = json.loads(ruta.read_text())
    cap_otro = cv2.VideoCapture(str(VIDEOS / calibracion["video"]))
    cap_otro.set(cv2.CAP_PROP_POS_FRAMES, calibracion["frame"])
    ok, referencia = cap_otro.read()
    cap_otro.release()
    t = leer_ficha(nombre)["duracion"] / 2
    imagen, _ = leer_cuadro(nombre, t)
    G = calibrate._Registrador(None, calibracion, ref_img=referencia).homografia_de(imagen)[0] if ok else None
    if G is None:
        raise NoSePuede("La cámara quedó muy distinta entre los dos tiempos. Marcá los puntos en este.")
    xy = cv2.perspectiveTransform(np.float32([calibracion["pixel_points"]]), G.astype(np.float32))[0]
    alto, ancho = imagen.shape[:2]
    return {"t": t, "puntos": [{"nombre": n, "x": round(float(x), 1), "y": round(float(y), 1)}
                               for n, (x, y) in zip(calibracion["point_names"], xy) if 0 <= x < ancho and 0 <= y < alto]}


def _exigir_revision(prueba: dict, revisada: bool) -> None:
    if prueba["veredicto"] != "ok" and not revisada:
        raise NoSePuede("El control no dio bien. Mirá si las líneas calzan con las de la cancha y confirmalo.")


def guardar_cancha(nombre: str, t: float, puntos: list[dict], revisada: bool, quien: str) -> None:
    """Deja los puntos para que la cola calibre. Si el control no dio bien, alguien tiene que decir que miró la imagen."""
    prueba = probar_cancha(nombre, t, puntos)
    _exigir_revision(prueba, revisada)
    CALIBRACION.mkdir(parents=True, exist_ok=True)
    _puntos(nombre).write_text(json.dumps({
        "video": _video(nombre).name, "frame": leer_cuadro(nombre, t)[1], "t": t, "origen": "marcados_en_pantalla",
        "descripcion": f"Marcados por {quien}. Control al guardar: {prueba['veredicto']}" + (", aceptado mirando la imagen." if revisada else "."),
        "puntos": [{"nombre": p["nombre"], "px": [p["x"], p["y"]]} for p in puntos]}, indent=2, ensure_ascii=False))
    encolar(nombre)


# ── Si la cámara se movió ───────────────────────────────────
def _tramos(nombre: str) -> list[dict]:
    """Las partes que no entran en el análisis, y si se pueden corregir con probar_tramo()."""
    ya = json.loads(_salida(nombre, "homography.json").read_text()).get("tramos", [])
    metros = pd.read_parquet(_salida(nombre, "coords_field.parquet"), columns=["frame"])
    return [{"desde": t["desde"], "hasta": t["hasta"],
             # shortcut: una sola corrección por parte; si ahí la movieron dos veces, el resto va por consola (--propagar-tramo).
             "corregible": t["motivo"] == "no_vale" and t["hasta"] - t["desde"] >= MIN_TRAMO_S
                           and not any(c["desde"] < t["hasta"] and t["desde"] < c["hasta"] for c in ya)}
            for t in tramos_no_validos(metros)]


def probar_tramo(nombre: str, desde: float) -> dict:
    """Cómo queda la cancha en esa parte, corrida lo mismo que se movió la cámara (ver calibrate.propagar_tramo)."""
    tramo = next((x for x in _tramos(nombre) if x["corregible"] and x["desde"] == desde), None)
    if estado(nombre)["estado"] != "listo" or not tramo:
        raise NoSePuede("Esa parte del video no necesita corrección.")
    calibracion = json.loads(_salida(nombre, "homography.json").read_text())
    t = (tramo["desde"] + tramo["hasta"]) / 2
    imagen, cuadro = leer_cuadro(nombre, t)
    cap = cv2.VideoCapture(str(_video(nombre)))
    G, _ = calibrate._Registrador(cap, calibracion).homografia_de(imagen)
    cap.release()
    if G is None:
        raise NoSePuede("La imagen cambió demasiado para corregirla sola. Esa parte queda fuera del análisis.")
    H = np.array(calibracion["homography_matrix"]) @ np.linalg.inv(G)
    return {**_control(nombre, imagen, H, np.float32(calibracion["real_points"]), medidas(nombre)), "corrimiento": {},
            "t": t, "hasta": tramo["hasta"], "cuadro": cuadro}


def corregir_tramo(nombre: str, desde: float, revisada: bool) -> None:
    prueba = probar_tramo(nombre, desde)
    _exigir_revision(prueba, revisada)
    calibrate.propagar_tramo(_video(nombre), _salida(nombre, "homography.json"), desde, prueba["hasta"], prueba["cuadro"])
    encolar(nombre)   # la calibración es más nueva que las posiciones: las vuelve a pasar a metros
