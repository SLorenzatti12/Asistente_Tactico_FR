"""Procesar un video desde la interfaz, de punta a punta: solo el detector es simulado.

Corre sobre una copia de backend/, porque los pasos son comandos que escriben en data/."""
import json
import shutil
import subprocess
import sys
import time

import cv2
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import main as api
from api import sesion
from conftest import ROOT
from src import partidos, procesamiento
from src.db import estadio_repo, partido_repo, usuarios_repo
from src.homography import calibrate
from src.homography.medidas_cancha import completar_medidas
from src.homography.tramos_validos import CLAVE_TRAMOS_NO_VALIDOS
from src.utils import procedencia

sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import crear_demo  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="falta ffmpeg")
CLAVE, SEGUNDOS, ARRIBA, ABAJO = "clave-de-prueba", 30, 120, 80   # lo que sobra arriba y abajo de la cancha
# Un detector que "ve" lo simulado. Los tests lo hacen fallar con el nombre del video.
DETECTOR = """
import shutil, sys
from pathlib import Path
video = Path(sys.argv[1])
if "falla" in video.stem: sys.exit("no anda")
print("Frames:  50%|███  | 750/1500 [01:15<01:15, 10.0fr/s]", flush=True)
salidas = Path(__file__).parents[3] / "data" / "outputs"
if "nada" not in video.stem: shutil.copy(salidas.parent / "simulado.parquet", salidas / f"{video.stem}_coords.parquet")
"""


@pytest.fixture(scope="module")
def simulado(tmp_path_factory):
    """El partido simulado, filmado con cielo arriba y tribuna abajo."""
    carpeta = tmp_path_factory.mktemp("simulado")
    with pytest.MonkeyPatch.context() as m:
        m.setattr(crear_demo, "SEGUNDOS", SEGUNDOS)
        gente, df = crear_demo.simular(1)
        crear_demo.filmar(gente, carpeta / "cancha.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-i", carpeta / "cancha.mp4", "-vf", f"pad=in_w:in_h+{ARRIBA + ABAJO}:0:{ARRIBA}:navy",
                    "-pix_fmt", "yuv420p", carpeta / "entero.mp4"], check=True)
    alto = df["feet_y"] - df["y1"]
    df = df.assign(x1=df["cx"] - alto * 0.2, x2=df["cx"] + alto * 0.2, y2=df["feet_y"], conf=0.9)
    df.drop(columns=["team", "field_x", "field_y"]).to_parquet(carpeta / "coords.parquet")
    return carpeta, df


@pytest.fixture
def cliente(base, simulado, tmp_path, monkeypatch):
    shutil.copytree(ROOT / "backend", tmp_path / "backend", ignore=shutil.ignore_patterns("__pycache__"))
    datos = tmp_path / "data"
    (datos / "outputs").mkdir(parents=True)
    (datos / "db").mkdir()
    (tmp_path / "backend/src/detection/run_inference.py").write_text(DETECTOR)
    shutil.copy(simulado[0] / "coords.parquet", datos / "simulado.parquet")
    for modulo in list(sys.modules.values()):
        if getattr(modulo, "DB_PATH", None) == base:
            monkeypatch.setattr(modulo, "DB_PATH", datos / "db" / "analizador.sqlite")
    monkeypatch.setattr(partidos, "ROOT", tmp_path)
    monkeypatch.setattr(partidos, "OUTPUTS", datos / "outputs")
    monkeypatch.setattr(procesamiento, "VIDEOS", datos / "videos")
    monkeypatch.setattr(procesamiento, "CALIBRACION", datos / "calibracion")
    monkeypatch.setattr(procesamiento, "impedimento", lambda: None)
    monkeypatch.setattr(procesamiento, "_clave_del_detector", lambda: "x")
    monkeypatch.setattr(sesion, "_sesiones", {})
    usuarios_repo.init_usuarios_table()
    for rol in ("analyst", "coach"):
        usuarios_repo.crear_usuario(rol, rol, rol, CLAVE)
    with TestClient(api.app) as c:
        c.post("/api/sesion", json={"usuario": "analyst", "contrasena": CLAVE})
        yield c


def _subir(c, video, partido="Uno vs Otro", tiempo=1, archivo="IMG_1.MOV"):
    estadio = c.get("/api/estadios").json() or [c.post("/api/estadios", json={"nombre": "Prueba", "largo": 105, "ancho": 68}).json()]
    with open(video, "rb") as f:
        return c.put("/api/cargas", params={"partido": partido, "tiempo": tiempo, "estadio": estadio[0]["id"], "archivo": archivo}, content=f.read())


def _esperar(c, nombre, estados, segundos=90):
    limite = time.time() + segundos
    while True:
        carga = next(x for x in c.get("/api/cargas").json()["cargas"] if x["nombre"] == nombre)
        if carga["estado"] in estados:
            return carga
        assert time.time() < limite, carga
        time.sleep(0.1)


def _marcar(c, nombre, puntos, corrido=0.0):
    """Los puntos donde de verdad están en la imagen recortada."""
    referencias = c.get(f"/api/cargas/{nombre}/cancha").json()["referencias"]
    return [{"nombre": p, "x": float(x) + corrido * (-1) ** i, "y": float(y)}
            for i, p in enumerate(puntos) for x, y in crear_demo._pixel(*referencias[p])]


PUNTOS = ["esquina_sup_izq", "esquina_sup_der", "circulo_mitad_sup", "circulo_mitad_inf", "area_grande_sup_der", "area_grande_inf_der", "mitad_linea_inf"]


def test_de_punta_a_punta(cliente, simulado):
    c, (carpeta, verdad) = cliente, simulado
    carga = _subir(c, carpeta / "entero.mp4").json()
    nombre = carga["nombre"]
    assert (nombre, carga["estado"], round(carga["duracion"])) == ("uno_vs_otro_t1", "encuadre", SEGUNDOS)
    assert _subir(c, carpeta / "entero.mp4").status_code == 409   # ese tiempo ya está

    # La franja: se elige una vez, y enseguida se puede marcar la cancha sobre la imagen recortada.
    encuadre = c.get(f"/api/cargas/{nombre}/encuadre").json()
    assert (encuadre["arriba"], encuadre["abajo"]) == (0, encuadre["alto"]) == (0, crear_demo.H + ARRIBA + ABAJO)
    franja = {"arriba": ARRIBA, "abajo": ARRIBA + crear_demo.H}
    assert c.put(f"/api/cargas/{nombre}/encuadre", json=franja).status_code == 200
    assert c.put(f"/api/cargas/{nombre}/encuadre", json=franja).status_code == 409
    imagen = cv2.imdecode(np.frombuffer(c.get(f"/api/cargas/{nombre}/cuadro", params={"t": 10}).content, np.uint8), 1)
    assert imagen.shape[:2] == (crear_demo.H, crear_demo.W)

    prueba = f"/api/cargas/{nombre}/cancha/prueba"
    bien = {"t": 10, "puntos": _marcar(c, nombre, PUNTOS)}
    r = c.post(prueba, json=bien).json()
    assert r["veredicto"] == "ok" and r["error"] < 0.3 and max(r["corrimiento"].values()) < 0.1
    x, y = r["lineas"]["linea_media"][0][0]
    assert np.allclose((x, y), crear_demo._pixel(52.5, 0)[0], atol=1)

    # Pocos puntos, o casi en línea, no se aceptan ni diciendo que se miró la imagen.
    en_linea = ["mitad_linea_sup", "circulo_mitad_sup", "centro_cancha", "circulo_mitad_inf", "mitad_linea_inf", "esquina_sup_izq"]
    for malos, motivo in ((PUNTOS[:5], "al menos 6"), (en_linea, "en línea"), (PUNTOS[:3] * 2, "repetido")):
        r = c.post(prueba, json={"t": 10, "puntos": _marcar(c, nombre, malos)})
        assert r.status_code == 409 and motivo in r.json()["detail"]
    # Corridos: el control lo ve, y para guardarlos hay que decir que se miró.
    mal = {"t": 10, "puntos": _marcar(c, nombre, PUNTOS, corrido=60)}
    assert c.post(prueba, json=mal).json()["veredicto"] != "ok"
    assert c.put(f"/api/cargas/{nombre}/cancha", json={**mal, "revisada": False}).status_code == 409

    assert c.put(f"/api/cargas/{nombre}/cancha", json={**bien, "revisada": False}).status_code == 200
    final = _esperar(c, nombre, ("listo", "detenido"))
    assert (final["estado"], final["error"], final["sin_calibrar"]) == ("listo", None, [])
    assert [(p["nombre"], p["tiempos"][0]["match_name"]) for p in c.get("/api/partidos").json()] == [("Uno vs Otro", nombre)]

    # Lo que salió es lo que se simuló: metros y equipos.
    salida = pd.read_parquet(partidos.OUTPUTS / f"{nombre}_coords_field.parquet")
    df = salida.merge(
        verdad[["frame", "track_id", "field_x", "field_y", "team"]], on=["frame", "track_id"], suffixes=("", "_real"))
    jugadores = df[df["class_name"] == "player"]
    assert np.hypot(jugadores["field_x"] - jugadores["field_x_real"], jugadores["field_y"] - jugadores["field_y_real"]).median() < 0.3
    con_equipo = jugadores.dropna(subset=["team"])
    assert len(con_equipo) > 0.8 * len(jugadores) and (con_equipo["team"] == con_equipo["team_real"]).mean() > 0.95
    assert salida.attrs["medidas_cancha"]["estadio"] == "Prueba"
    assert not list(procesamiento.VIDEOS.glob("*_original*"))   # la copia subida no queda ocupando lugar
    assert c.delete(f"/api/cargas/{nombre}").status_code == 409   # ya es un partido, con sus tags

    # Si la cámara se movió, se avisa qué parte quedó afuera del análisis.
    salida.attrs[CLAVE_TRAMOS_NO_VALIDOS] = [{"desde": 5.0, "hasta": 9.5, "motivo": "la cámara se movió"}]
    salida.to_parquet(partidos.OUTPUTS / f"{nombre}_coords_field.parquet")
    assert _esperar(c, nombre, ("listo",))["sin_calibrar"] == [{"desde": 5.0, "hasta": 9.5, "corregible": False}]   # es muy corta

    # El segundo tiempo arranca con la franja y los puntos del primero.
    _subir(c, carpeta / "entero.mp4", tiempo=2)
    assert c.get("/api/cargas/uno_vs_otro_t2/encuadre").json()["arriba"] == ARRIBA
    c.put("/api/cargas/uno_vs_otro_t2/encuadre", json=franja)
    copiados = {p["nombre"]: (p["x"], p["y"]) for p in c.get("/api/cargas/uno_vs_otro_t2/cancha/otro-tiempo").json()["puntos"]}
    assert all(np.allclose(copiados[p["nombre"]], (p["x"], p["y"]), atol=1.5) for p in bien["puntos"])


def test_la_camara_se_movio(cliente, simulado, tmp_path, monkeypatch):
    """Alguien toca el trípode: esa parte queda afuera hasta que una persona mira que las líneas calcen."""
    c, (carpeta, verdad), desde, quieta, corrido = cliente, simulado, 12, 14, (24, 6)   # de 12 a 14 la están moviendo
    movido = lambda x, y: f"setpts=PTS-STARTPTS,crop=iw-{x}:ih-{y}:0:0,pad=iw+{x}:ih+{y}:{x}:{y}"   # noqa: E731
    subprocess.run(["ffmpeg", "-v", "error", "-i", carpeta / "cancha.mp4", "-filter_complex",
                    f"[0]split=3[a][b][c];[a]trim=end={desde}[a];[b]trim={desde}:{quieta},{movido(100, 40)}[b];[c]trim=start={quieta},{movido(*corrido)}[c];[a][b][c]concat=3",
                    "-pix_fmt", "yuv420p", tmp_path / "movido.mp4"], check=True)
    df = pd.read_parquet(carpeta / "coords.parquet")
    for columna, d in (("cx", 0), ("x1", 0), ("x2", 0), ("feet_y", 1), ("y1", 1), ("y2", 1)):
        df.loc[df["time_sec"] >= quieta, columna] += corrido[d]
    df.to_parquet(partidos.OUTPUTS.parent / "simulado.parquet")

    def error(nombre):
        d = pd.read_parquet(partidos.OUTPUTS / f"{nombre}_coords_field.parquet").merge(verdad, on=["frame", "track_id"], suffixes=("", "_real"))
        d = d[(d["class_name"] == "player") & (d["time_sec"] > quieta)]
        return np.hypot(d["field_x"] - d["field_x_real"], d["field_y"] - d["field_y_real"]).median()

    nombre = _subir(c, tmp_path / "movido.mp4").json()["nombre"]
    c.put(f"/api/cargas/{nombre}/encuadre", json={"arriba": 0, "abajo": crear_demo.H})
    c.put(f"/api/cargas/{nombre}/cancha", json={"t": 5, "puntos": _marcar(c, nombre, PUNTOS), "revisada": False})
    (tramo,) = _esperar(c, nombre, ("listo", "detenido"))["sin_calibrar"]
    assert abs(tramo["desde"] - desde) <= 1 and tramo["hasta"] > SEGUNDOS - 1 and tramo["corregible"]
    assert error(nombre) > 1

    ruta = f"/api/cargas/{nombre}/tramo"
    r = c.get(ruta, params={"desde": tramo["desde"]}).json()
    assert r["veredicto"] == "ok" and tramo["desde"] < r["t"] < tramo["hasta"]
    assert np.allclose(r["lineas"]["linea_media"][0][0], crear_demo._pixel(52.5, 0)[0] + corrido, atol=2)
    assert c.put(ruta, json={"desde": 3, "revisada": True}).status_code == 409   # ahí la cámara no se movió
    assert c.put(ruta, json={"desde": tramo["desde"], "revisada": False}).status_code == 200
    final = _esperar(c, nombre, ("listo", "detenido"))
    assert error(nombre) < 0.3
    # Lo que tardaron en moverla sigue afuera, aunque el video sea largo y se mire cada muchos segundos.
    monkeypatch.setattr(calibrate, "ESTABILIDAD_MIN_MUESTRAS", 3)
    calibracion = json.loads((partidos.OUTPUTS / f"{nombre}_homography.json").read_text())
    for (resto,) in (final["sin_calibrar"], calibrate.verificar_estabilidad(procesamiento.VIDEOS / f"{nombre}.mp4", calibracion)["tramos_no_validos"]):
        assert abs(resto["desde"] - desde) <= 1 and abs(resto["hasta"] - quieta) <= 1 and not resto.get("corregible")


def test_cada_linea_tiene_un_nombre_para_la_pantalla():
    textos = (ROOT / "frontend/src/lib/referencias.ts").read_text()
    assert [n for n in calibrate._lineas_cancha(completar_medidas(None)) if f"{n}:" not in textos] == []


def test_lo_que_sale_mal(cliente, simulado, tmp_path):
    c, video = cliente, simulado[0] / "entero.mp4"
    (tmp_path / "roto.mov").write_bytes(b"esto no es un video")
    assert _subir(c, tmp_path / "roto.mov").status_code == 409
    assert _subir(c, tmp_path / "roto.mov", archivo="../../algo.exe").status_code == 409
    assert not list(procesamiento.VIDEOS.iterdir()) and c.get("/api/cargas").json()["cargas"] == []
    # Un nombre que se parece al del partido simulado no puede abrir la entrada sin contraseña.
    assert _subir(c, video, partido="Demo de prueba").json()["nombre"] == "partido_demo_de_prueba_t1"

    # Se corta el detector, o termina sin ver a nadie: queda detenido, con aviso, y se puede sacar.
    for partido in ("Falla", "Nada"):
        nombre = _subir(c, video, partido=partido).json()["nombre"]
        c.put(f"/api/cargas/{nombre}/encuadre", json={"arriba": 0, "abajo": crear_demo.H + ARRIBA + ABAJO})
        carga = _esperar(c, nombre, ("detenido",))
        assert carga["error"] and c.post(f"/api/cargas/{nombre}/continuar").status_code == 200
        _esperar(c, nombre, ("detenido",))
        assert c.delete(f"/api/cargas/{nombre}").status_code == 204
        assert partido_repo.tiempos_de(partido) == [] and not list(tmp_path.glob(f"data/*/{nombre}*"))
    assert c.get("/api/cargas/no_existe/cancha").status_code == 404

    c.post("/api/sesion", json={"usuario": "coach", "contrasena": CLAVE})
    assert c.get("/api/cargas").status_code == 403 and _subir_sin_permiso(c) == 403


def _subir_sin_permiso(c) -> int:
    return c.put("/api/cargas", params={"partido": "X", "tiempo": 1, "estadio": 1, "archivo": "x.mp4"}, content=b"x").status_code


def test_quitar_mientras_se_procesa(cliente, simulado, monkeypatch):
    c = cliente
    nombre = _subir(c, simulado[0] / "entero.mp4", partido="Largo").json()["nombre"]
    monkeypatch.setattr(procesamiento, "_comando", lambda *_: ["sleep", "60"])
    c.put(f"/api/cargas/{nombre}/encuadre", json={"arriba": 0, "abajo": 400})
    _esperar(c, nombre, ("procesando",))
    assert c.delete(f"/api/cargas/{nombre}").status_code == 204
    assert procesamiento._cola == [] and c.get("/api/cargas").json()["cargas"] == []


def test_medidas_de_un_estadio_que_ya_existe(cliente):
    nuevo = {"nombre": "La Cancha", "largo": 100, "ancho": 65}
    assert cliente.post("/api/estadios", json=nuevo).status_code == 201
    assert cliente.post("/api/estadios", json={**nuevo, "ancho": 70}).status_code == 409
    assert estadio_repo.get_estadio("La Cancha")["ancho_m"] == 65


def test_lo_que_falta_no_cuenta_el_arranque_del_detector(tmp_path, monkeypatch):
    """Con un video de un minuto llegó a decir «17 minutos»: contaba como avance lo que tarda en cargar el modelo."""
    log = tmp_path / "proceso.log"
    monkeypatch.setattr(procesamiento, "_log", lambda nombre: log)
    barra = "Frames:   0%|          | 0/1500 [00:00<?, ?fr/s]\rFrames:   {}%|▏         | {}/1500 [00:02<{}, 10.1fr/s]"
    for p, cuadros, falta, esperado in ((1, 15, "02:59", (1, None)), (2, 30, "02:25", (2, 145)), (3, 45, "1:02:03", (3, 3723))):
        log.write_text(barra.format(p, cuadros, falta))
        assert procesamiento._avance("x", "detectar", van=60) == esperado
    log.write_text("Cargando el modelo")
    assert procesamiento._avance("x", "detectar", van=60) == (None, None)


def test_las_posiciones_no_se_leen_a_medio_escribir(tmp_path, monkeypatch):
    """La pantalla consulta el avance justo cuando un paso reescribe el archivo: tiene que ver el anterior o el nuevo."""
    ruta, df = tmp_path / "x_coords_field.parquet", pd.DataFrame({"frame": [1, 2]})
    procedencia.escribir_parquet_con_meta(df, ruta, {"paso": 1})

    def a_medias(tabla, destino):
        with open(destino, "wb") as f:
            f.write(b"PAR1")
        assert procedencia.leer_meta(ruta) == {"paso": 1}
        raise OSError("sin espacio")

    monkeypatch.setattr(procedencia.pq, "write_table", a_medias)
    with pytest.raises(OSError):
        procedencia.escribir_parquet_con_meta(df, ruta, {"paso": 2})
    assert len(pd.read_parquet(ruta)) == 2
