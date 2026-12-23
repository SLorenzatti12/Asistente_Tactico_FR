"""
Partido simulado, para mostrar el sistema sin datos de nadie
=============================================================
    python3 backend/scripts/crear_demo.py

Agrega a data/ un partido inventado de dos tiempos de 4 minutos: posiciones,
video, tags, paradas, plantel (los apellidos son de árboles) y planilla. Las
posiciones se simulan; las estadísticas, los momentos y el informe los calcula el
sistema, igual que con un partido real. Crea además el usuario `invitado`, de solo
lectura, que en una instalación con VETA_DEMO=1 entra sin contraseña
(docs/despliegue.md). Si el partido ya está cargado, no hace nada.
"""
import secrets
import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter1d

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import partidos  # noqa: E402
from src.analysis import momentos  # noqa: E402
from src.analysis.tactical_patterns import criterios_completos  # noqa: E402
from src.db import eventos_repo, partido_repo, revision_patrones_repo, roster_repo, semaforo_repo, team_repo, usuarios_repo  # noqa: E402
from src.detection.video_anotado import EscritorVideo, dibujar_cajas  # noqa: E402
from src.homography.medidas_cancha import MEDIDAS_REGLAMENTARIAS as MEDIDAS  # noqa: E402

PARTIDO, EQUIPO, AUTOR = "Partido simulado", "Primera (simulada)", "demostracion"
FPS, SALTO = 25, 3          # como run_inference --skip 3
SEGUNDOS = 240
LARGO, ANCHO = MEDIDAS["largo"], MEDIDAS["ancho"]
# Lugar de cada jugador respecto del centro de su bloque (m): hacia adelante y a lo ancho.
FORMACION = np.array([(-15, -20), (-17, -7), (-17, 7), (-15, 20), (0, -21), (-3, -7), (-3, 7), (0, 21), (13, -7), (15, 8)], float)
PARADAS = {1: [(58, 81), (150, 171)], 2: [(40, 60), (118, 142), (196, 214)]}
# Lo que el sistema tiene que encontrar: un volante que juega lejos de su línea y un central que no sale.
LEJOS_DE_SU_LINEA, NO_SALE = ("home", 4), ("away", 2)
CORTES = {("home", 1): 95, ("home", 8): 160, ("away", 5): 120, ("away", 9): 70}   # el seguimiento real también cambia de número

COMENTARIOS = {"desconectado": "Queda lejos y deja un hueco en el medio. Mostrarlo en la charla.",
               "no_achica": "El equipo sale y él se queda: habilita a los delanteros."}
PLANTEL = [("Algarrobo", "Bruno"), ("Aromo", "Dante"), ("Ceibo", "Franco"), ("Espinillo", "Joel"), ("Jacarandá", "Lautaro"),
           ("Lapacho", "Nahuel"), ("Molle", "Ramiro"), ("Ombú", "Thiago"), ("Quebracho", "Uriel"), ("Sauce", "Valentín"),
           ("Tala", "Ezequiel"), ("Timbó", "Gael"), ("Tipa", "Ignacio"), ("Ñandubay", "Milo")]
MINUTOS = [90, 90, 90, 90, 68, 90, 90, 90, 74, 90, 90, 22, 16, 0]


def _ruido(rng, suavidad_seg: float, escala: float, columnas: int = 1) -> np.ndarray:
    """Vaivén suave al azar, con desvío `escala` (m)."""
    r = gaussian_filter1d(rng.standard_normal((SEGUNDOS * FPS, columnas)), suavidad_seg * FPS, axis=0)
    return r / r.std() * escala


def simular(tiempo: int) -> tuple[dict, pd.DataFrame]:
    """{(clase, equipo, jugador): (x, y) por cuadro del video} y la tabla que sale de procesar un video real."""
    rng = np.random.default_rng(tiempo)
    n = SEGUNDOS * FPS
    pelota_x = np.clip(LARGO / 2 + _ruido(rng, 6, 21)[:, 0], 5, LARGO - 5)
    pelota_y = np.clip(ANCHO / 2 + _ruido(rng, 5, 15)[:, 0], 3, ANCHO - 3)
    gente = {("ball", None, 0): (pelota_x, pelota_y),
             ("referee", None, 0): (pelota_x * 0.8 + 10 + _ruido(rng, 3, 2)[:, 0], pelota_y * 0.6 + 20)}
    estirado = 1 + _ruido(rng, 12, 0.13)[:, 0]
    for equipo, sentido in (("home", 1), ("away", -1)):
        propia = 0 if sentido == 1 else LARGO   # su línea de fondo
        centro_x = LARGO / 2 + 0.6 * (pelota_x - LARGO / 2) - sentido * 5
        centro_y = ANCHO / 2 + 0.4 * (pelota_y - ANCHO / 2)
        vaiven_x, vaiven_y = _ruido(rng, 1.6, 2.2, 10), _ruido(rng, 1.6, 2.4, 10)
        for i, (adelante, costado) in enumerate(FORMACION):
            x = centro_x + sentido * adelante * estirado + vaiven_x[:, i]
            y = centro_y + costado + vaiven_y[:, i]
            if (equipo, i) == LEJOS_DE_SU_LINEA:
                x = x - sentido * 13
            if (equipo, i) == NO_SALE:
                x = 0.25 * x + 0.75 * (LARGO / 2 - sentido * 27)
            gente["player", equipo, i] = (x, y)
        gente["goalkeeper", equipo, 10] = (propia + sentido * (7 + 0.06 * np.abs(pelota_x - propia)) + _ruido(rng, 2, 0.6)[:, 0],
                                           ANCHO / 2 + 0.12 * (pelota_y - ANCHO / 2))
    # Con el juego detenido, todos siguen el mismo recorrido pero casi quietos.
    ritmo = np.ones(n)
    for a, b in PARADAS[tiempo]:
        ritmo[a * FPS:b * FPS] = 0.12
    reloj = np.cumsum(gaussian_filter1d(ritmo, FPS))
    gente = {quien: tuple(np.interp(reloj, np.arange(n), eje) for eje in donde) for quien, donde in gente.items()}
    if tiempo == 2:   # cambian de lado
        gente = {quien: (LARGO - x, y) for quien, (x, y) in gente.items()}
    gente = {quien: (np.clip(x, 0.5, LARGO - 0.5), np.clip(y, 0.5, ANCHO - 0.5)) for quien, (x, y) in gente.items()}

    cuadros = np.arange(0, n, SALTO)
    tablas = []
    for orden, (quien, (x, y)) in enumerate(gente.items()):
        clase, equipo, _ = quien
        t = cuadros / FPS
        corte = CORTES.get(quien[1:], SEGUNDOS + 1) if clase == "player" else SEGUNDOS + 1
        vistos = (t < corte) | (t > corte + 1.2)
        if clase == "ball":   # el detector la ve poco
            vistos = rng.random(len(t)) < 0.15
        tablas.append(pd.DataFrame({
            "frame": cuadros, "time_sec": t.round(2), "track_id": -1 if clase == "ball" else np.where(t < corte, orden, orden + 40),
            "class_name": clase, "team": equipo, "field_x": x[cuadros], "field_y": y[cuadros]})[vistos])
    df = pd.concat(tablas).sort_values(["frame", "track_id"], ignore_index=True)
    df.attrs = {"medidas_cancha": dict(MEDIDAS), "equipos_info": {
        "ids_arquero": [int(i) for i in df.loc[df["class_name"] == "goalkeeper", "track_id"].unique()]}}
    return gente, df


# ── Video ───────────────────────────────────────────────────
W, H = 1600, 500
_A_PIXELES = cv2.getPerspectiveTransform(np.float32([(0, 0), (LARGO, 0), (LARGO, ANCHO), (0, ANCHO)]),
                                         np.float32([(330, 118), (1270, 118), (1575, 470), (25, 470)]))
CAMISETA = {"home": (235, 238, 240), "away": (150, 70, 25), None: (40, 40, 40)}   # BGR


def _pixel(x, y) -> np.ndarray:
    return cv2.perspectiveTransform(np.float32([np.column_stack([np.atleast_1d(x), np.atleast_1d(y)])]), _A_PIXELES)[0]


def _fondo() -> np.ndarray:
    img = np.full((H, W, 3), (44, 40, 36), np.uint8)
    img[96:] = (52, 104, 58)
    for i in range(0, 14, 2):   # franjas del corte de pasto
        a, b = LARGO * i / 14, LARGO * (i + 1) / 14
        cv2.fillPoly(img, [_pixel([a, b, b, a], [0, 0, ANCHO, ANCHO]).astype(int)], (58, 116, 65))
    angulo = np.linspace(0, 2 * np.pi, 80)
    lineas = [([0, LARGO, LARGO, 0], [0, 0, ANCHO, ANCHO], True), ([LARGO / 2] * 2, [0, ANCHO], False),
              (LARGO / 2 + MEDIDAS["radio_circulo"] * np.cos(angulo), ANCHO / 2 + MEDIDAS["radio_circulo"] * np.sin(angulo), True)]
    for area in ("area_grande", "area_chica"):
        largo, medio = MEDIDAS[f"{area}_largo"], MEDIDAS[f"{area}_ancho"] / 2
        for fondo, dentro in ((0, largo), (LARGO, LARGO - largo)):
            lineas.append(([fondo, dentro, dentro, fondo], [ANCHO / 2 - medio] * 2 + [ANCHO / 2 + medio] * 2, False))
    for x, y, cerrada in lineas:
        cv2.polylines(img, [(_pixel(x, y) * 8).astype(int)], cerrada, (205, 222, 210), 2, cv2.LINE_AA, shift=3)
    cv2.putText(img, "PARTIDO SIMULADO", (W // 2 - 190, 62), cv2.FONT_HERSHEY_DUPLEX, 1.1, (200, 200, 200), 1, cv2.LINE_AA)
    return img


def filmar(gente: dict, df: pd.DataFrame, ruta: Path) -> None:
    fondo = _fondo()
    pies = {quien: _pixel(x, y) for quien, (x, y) in gente.items()}
    metro = {quien: _pixel(x + 0.5, y)[:, 0] - _pixel(x - 0.5, y)[:, 0] for quien, (x, y) in gente.items()}   # px
    numeros = {(f, c, e if isinstance(e, str) else None): g for (f, c, e), g in
               df.groupby(["frame", "class_name", "team"], dropna=False)[["track_id", "field_x"]]}
    video = EscritorVideo(ruta, FPS, W, H)
    cajas: list = []
    for i in range(SEGUNDOS * FPS):
        img = fondo.copy()
        nuevas = []
        for quien in sorted(gente, key=lambda q: pies[q][i][1]):   # de atrás para adelante
            clase, equipo, _ = quien
            (px, py), m = pies[quien][i], metro[quien][i]
            if clase == "ball":
                cv2.circle(img, (int(px), int(py - 0.2 * m)), max(2, int(0.2 * m)), (255, 255, 255), -1, cv2.LINE_AA)
                continue
            alto, medio = 1.85 * m, 0.3 * m
            color = CAMISETA[equipo] if clase != "goalkeeper" else (60, 190, 120) if equipo == "home" else (60, 60, 200)
            paso = 0.25 * m * np.sin(i * 0.5 + px)
            cv2.ellipse(img, (int(px), int(py)), (int(0.5 * m), int(0.18 * m)), 0, 0, 360, (38, 78, 44), -1, cv2.LINE_AA)
            for pie in (-paso, paso):
                cv2.line(img, (int(px), int(py - 0.45 * alto)), (int(px + pie), int(py)), (35, 35, 35), max(2, int(0.2 * m)), cv2.LINE_AA)
            cv2.rectangle(img, (int(px - medio), int(py - 0.85 * alto)), (int(px + medio), int(py - 0.42 * alto)), color, -1)
            cv2.circle(img, (int(px), int(py - 0.92 * alto)), max(2, int(0.17 * m)), (120, 150, 190), -1, cv2.LINE_AA)
            if i % SALTO == 0:
                g = numeros.get((i, clase, equipo))
                fila = g.iloc[(g["field_x"] - gente[quien][0][i]).abs().argmin()] if g is not None else None
                if fila is not None and abs(fila["field_x"] - gente[quien][0][i]) < 1e-6:
                    nuevas.append((px - 0.55 * m, py - 1.05 * alto, px + 0.55 * m, py + 2, fila["track_id"], clase))
        if i % SALTO == 0:
            cajas = nuevas
        video.escribir(dibujar_cajas(img, cajas))
    video.cerrar()


# ── Lo que cargan el analista y el cuerpo técnico ───────────
def cargar(datos: dict[str, tuple[int, dict, pd.DataFrame]]) -> None:
    eventos_repo.init_db()
    team_repo.init_teams_table()
    roster_repo.init_roster_table()
    equipo = team_repo.create_team(EQUIPO)
    for nombre, (tiempo, gente, df) in datos.items():
        team_repo.set_match_team(nombre, equipo)
        for a, b in PARADAS[tiempo]:
            eventos_repo.alternar_parada(nombre, a, AUTOR)
            eventos_repo.alternar_parada(nombre, b, AUTOR)
            eventos_repo.save_event(nombre, "Pelota parada", b, "home" if a % 4 else "away", AUTOR)
        # Las jugadas salen de dónde está la pelota: cerca del arco propio es una salida; cerca del rival, presión.
        avance = gente["ball", None, 0][0] if tiempo == 1 else LARGO - gente["ball", None, 0][0]
        for desde in range(10, SEGUNDOS - 40, 45):
            tramo = avance[desde * FPS:(desde + 40) * FPS]
            eventos_repo.save_event(nombre, "Salida", desde + int(tramo.argmin()) // FPS, "home", AUTOR)
            eventos_repo.save_event(nombre, "Presión", desde + int(tramo.argmax()) // FPS, "home", AUTOR)
            eventos_repo.save_event(nombre, "Transición", desde + int(np.abs(np.gradient(tramo)).argmax()) // FPS, "away", AUTOR)
        criterios = criterios_completos()
        encontrados, _, _ = momentos.calcular(df, criterios, paradas=momentos.paradas_tagueadas(nombre))
        print(f"{nombre}: {len(encontrados)} momentos para revisar")
        for m in encontrados.head(1).to_dict("records"):
            revision_patrones_repo.guardar(nombre, m, "util", COMENTARIOS[m["patron"]], criterios, AUTOR)
    rng = np.random.default_rng(0)
    for (apellido, nombre), minutos, dorsal in zip(PLANTEL, MINUTOS, range(1, 99)):
        jugador, completo = roster_repo.add_player(equipo, apellido, nombre, dorsal), roster_repo.nombre_completo(nombre, apellido)
        semaforo_repo.guardar_minutos(PARTIDO, jugador, completo, minutos, AUTOR)
        for funcion in usuarios_repo.FUNCIONES if minutos else ():
            semaforo_repo.guardar_valoracion(PARTIDO, jugador, completo, funcion,
                                             str(rng.choice(semaforo_repo.RATINGS, p=[0.2, 0.45, 0.35])), AUTOR)


def main() -> None:
    partido_repo.init_partidos_table()
    if PARTIDO in partido_repo.list_partidos():
        sys.exit(f"«{PARTIDO}» ya está cargado.")
    partidos.OUTPUTS.mkdir(parents=True, exist_ok=True)
    datos = {}
    for tiempo in (1, 2):
        nombre = f"{partidos.PREFIJO_DEMO}t{tiempo}"
        gente, df = simular(tiempo)
        print(f"{nombre}: filmando…", flush=True)
        filmar(gente, df, partidos.video_anotado(nombre))
        df.to_parquet(partidos.OUTPUTS / f"{nombre}_coords_field.parquet")
        datos[nombre] = (tiempo, gente, df)
    usuarios_repo.init_usuarios_table()
    if usuarios_repo.obtener_por_usuario("invitado") is None:   # nadie sabe esta contraseña: entra con el botón
        usuarios_repo.crear_usuario("invitado", "Invitado", "viewer", secrets.token_urlsafe(24))
    cargar(datos)
    for nombre, (tiempo, _, _) in datos.items():
        partido_repo.set_tiempo(nombre, PARTIDO, tiempo)
    print(f"Listo: «{PARTIDO}».")


if __name__ == "__main__":
    main()
