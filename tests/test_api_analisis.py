"""Jugadores y momentos para revisar por la API."""
import json

import numpy as np
import pandas as pd
import pytest

from api import analisis
from api import main as api
from conftest import ROOT
from src import partidos
from src.analysis import momentos as analisis_momentos
from src.db import eventos_repo, revision_patrones_repo
from test_api import _ingresar, cliente  # noqa: F401 — el fixture


def _partido(segundos=200) -> pd.DataFrame:
    """Local a la izquierda. El 4 (local) juega siempre muy lejos de su línea."""
    filas = []
    for i in range(segundos * 2):
        t = i / 2
        vaiven = 8 * np.sin(t / 6)
        for equipo, base in (("home", 20), ("away", 82)):
            signo = 1 if equipo == "home" else -1
            for k in range(10):
                linea = k // 4
                filas.append({"frame": i * 5, "time_sec": t, "track_id": k + (1 if equipo == "home" else 101),
                              "class_name": "player", "team": equipo,
                              "field_x": base + signo * (linea * 11 + (k % 3)) + vaiven + (14 if equipo == "home" and k == 3 else 0),
                              "field_y": 6.0 + 6 * k + np.cos(t / 5)})
    df = pd.DataFrame(filas)
    df.attrs = {"medidas_cancha": {"largo": 102.0, "ancho": 75.0}}
    return df


@pytest.fixture
def partido(cliente):  # noqa: F811
    analisis._calculados.cache_clear()
    analisis._estadisticas.cache_clear()
    _partido().to_parquet(partidos.OUTPUTS / "suelto_coords_field.parquet")
    return cliente


def test_jugadores(partido):
    _ingresar(partido, "viewer")
    filas = partido.get("/api/partidos/suelto/jugadores").json()
    assert len(filas) == 20 and {f["equipo"] for f in filas} == {"home", "away"}
    assert all(f["tiempo"] > 190 and f["ver"] == pytest.approx(99.75) for f in filas)
    assert partido.get("/api/partidos/suelto/jugadores?vel_max=99").status_code == 422


def test_un_track_corto_no_tiene_velocidad_maxima(partido):
    df = _partido(20)
    df[df["time_sec"] < 4].to_parquet(partidos.OUTPUTS / "corto_coords_field.parquet")
    _ingresar(partido, "viewer")
    filas = partido.get("/api/partidos/corto/jugadores?min_cuadros=1").json()
    assert filas and all(f["vel_max"] is None for f in filas)   # NaN no es JSON


BASE = "/api/partidos/suelto/momentos"
FLOJOS = {"umbral_desconexion": 0.1, "proporcion_desconexion": 0.3}


def test_momentos_y_revision(partido):
    _ingresar(partido, "coach")
    m = partido.post(f"{BASE}/probar", json=FLOJOS).json()
    assert m["impedimento"] is None and m["momentos"], "el partido de prueba tiene que dar al menos un momento"
    momento = m["momentos"][0]
    yo = {"patron": momento["patron"], "numero": momento["numero"], "criterios": m["criterios"]}
    assert partido.put(f"{BASE}/revision", json={**yo, "veredicto": "util", "comentario": " se abre "}).status_code == 204
    tramo = momento["tramos"][0]
    assert partido.put(f"{BASE}/revision-tramo", json={**yo, "inicio": tramo["inicio"], "veredicto": "correcto"}).status_code == 204
    otra_vez = partido.post(f"{BASE}/probar", json=FLOJOS).json()["momentos"][0]
    assert (otra_vez["revision"]["veredicto"], otra_vez["revision"]["comentario"]) == ("util", "se abre")
    assert otra_vez["tramos"][0]["revision"]["veredicto"] == "correcto"
    # Queda con lo que midió el servidor y el criterio con que apareció.
    fila = revision_patrones_repo.vigentes("suelto")[(yo["patron"], yo["numero"])]
    assert fila["valor_tecnico"] == momento["valor"] and json.loads(fila["criterios"])["umbral_desconexion"] == 0.1
    o = partido.get("/api/opiniones").json()
    assert o["momentos"][0]["util"] == 1 and o["tramos"][0]["correcto"] == 1 and o["comentarios"][0]["autor"] == "coach"
    assert partido.put(f"{BASE}/revision", json={**yo, "numero": 555, "veredicto": "util"}).status_code == 404
    _ingresar(partido, "viewer")
    assert partido.put(f"{BASE}/revision", json={**yo, "veredicto": "util"}).status_code == 403


def test_no_recalcula_por_un_tag_pero_si_por_una_parada(partido, monkeypatch):
    calculos, original = [], analisis_momentos.calcular
    monkeypatch.setattr(analisis_momentos, "calcular", lambda *a: calculos.append(a) or original(*a))
    _ingresar(partido)
    assert partido.get(BASE).json()["detenido_fuente"] == "estimado"
    eventos_repo.save_event("suelto", "Pelota parada", 50.0, "home")
    assert partido.get(BASE).json()["pelotas_paradas"] == 1
    assert len(calculos) == 1
    for t in (10.0, 30.0):
        eventos_repo.alternar_parada("suelto", t)
    assert partido.get(BASE).json()["detenido_fuente"] == "tagueado"
    assert len(calculos) == 2


def test_criterios_invalidos(partido):
    _ingresar(partido)
    for malo in ({"umbral_desconexion": 9}, {"inventado": 1}):
        assert partido.post(f"{BASE}/probar", json=malo).status_code == 422


def test_avisa_por_que_no_hay_momentos(partido):
    _ingresar(partido, "viewer")
    df = _partido(20)
    df.drop(columns="team").to_parquet(partidos.OUTPUTS / "p_t1_coords_field.parquet")
    assert "equipos" in partido.get("/api/partidos/p_t1/momentos").json()["impedimento"]
    # Los dos tiempos con los equipos del mismo lado: el segundo no se analiza y el primero avisa.
    for n in ("p_t1", "p_t2"):
        _partido().to_parquet(partidos.OUTPUTS / f"{n}_coords_field.parquet")
    analisis._control.cache_clear()
    segundo, primero = (partido.get(f"/api/partidos/{n}/momentos").json() for n in ("p_t2", "p_t1"))
    assert "MISMO lado" in segundo["impedimento"] and not segundo["momentos"]
    assert primero["impedimento"] is None and primero["control"]["ok"] is False


def test_los_criterios_por_defecto_son_los_vigentes():
    assert analisis.Criterios().model_dump() == analisis.CRITERIOS_POR_DEFECTO


def test_el_contrato_de_la_interfaz_esta_al_dia():
    """Si falla: `npm run tipos` en frontend/, y revisar qué pantallas usan lo que cambió."""
    guardado = json.loads((ROOT / "frontend" / "src" / "api" / "openapi.json").read_text())
    assert guardado == json.loads(json.dumps(api.app.openapi()))
