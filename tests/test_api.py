import re

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import sesion
from api import main as api
from src import partidos
from src.db import partido_repo, registro_repo, usuarios_repo

CLAVE = "clave-de-prueba"
VIDEO = bytes(range(256)) * 10


@pytest.fixture
def cliente(base, tmp_path, monkeypatch):
    """Dos tiempos de un partido (el 2°, sin video) y un usuario por rol."""
    monkeypatch.setattr(partidos, "OUTPUTS", tmp_path)
    monkeypatch.setattr(sesion, "_sesiones", {})
    df = pd.DataFrame({
        "frame": [0, 0, 0, 3, 3], "time_sec": [0.0, 0.0, 0.0, 0.12, 0.12], "track_id": [1, 2, -1, 1, 9],
        "class_name": ["player", "player", "ball", "player", "goalkeeper"],
        "field_x": [50.0, 20.123, 30.0, 50.5, float("nan")], "field_y": [10.0, 60.0, 30.0, 10.0, 34.0],
        "team": ["home", "away", None, "home", "away"],
        "cx": [700.4, 300.0, 500.0, 706.0, 1500.0], "y1": [100.0, 200.0, 150.0, 101.0, 120.0], "feet_y": [140.0, 260.0, 156.0, 141.0, 160.0]})
    df.attrs = {"medidas_cancha": {"largo": 102.0, "ancho": 75.0}, "equipos_info": {"ids_arquero": [9]}}
    for nombre in ("p_t1", "p_t2"):
        df.to_parquet(tmp_path / f"{nombre}_coords_field.parquet")
    (tmp_path / "p_t1_tracked.mp4").write_bytes(VIDEO)
    partido_repo.init_partidos_table()
    partido_repo.set_tiempo("p_t1", "Uno vs Otro", 1)
    partido_repo.set_tiempo("p_t2", "Uno vs Otro", 2)
    for rol in usuarios_repo.ROLES:
        usuarios_repo.crear_usuario(rol, rol, rol, CLAVE)
    with TestClient(api.app) as c:
        yield c


def _ingresar(cliente, rol="analyst"):
    r = cliente.post("/api/sesion", json={"usuario": rol, "contrasena": CLAVE})
    assert r.status_code == 200
    return r


def test_sin_sesion_no_responde_nada(cliente):
    """Todas las rutas del contrato, incluidas las que se agreguen después."""
    for ruta, metodos in cliente.get("/openapi.json").json()["paths"].items():
        for metodo in metodos:
            if (metodo, ruta) in {("post", "/api/sesion"), ("get", "/api/sesion/invitado"), ("post", "/api/sesion/invitado")}:
                continue   # son para entrar
            url = re.sub(r"\{\w+\}", "1", ruta.replace("{match_name}", "p_t1"))
            assert cliente.request(metodo, url).status_code == 401, (metodo, ruta)


def test_ingresar_y_salir(cliente):
    r = _ingresar(cliente)
    assert "taguear" in r.json()["permisos"] and "hash_contrasena" not in r.json()
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" not in cookie   # http en la laptop
    assert cliente.get("/api/sesion").json()["usuario"] == "analyst"
    token = cliente.cookies[sesion.COOKIE]
    assert cliente.delete("/api/sesion").status_code == 204
    cliente.cookies.set(sesion.COOKIE, token)   # el token viejo ya no sirve
    assert cliente.get("/api/sesion").status_code == 401


def test_con_https_la_cookie_no_viaja_sin_cifrar(cliente):
    cliente.base_url = "https://veta.example"
    assert "secure" in _ingresar(cliente).headers["set-cookie"].lower()


def test_invitado_solo_en_una_demostracion(cliente, monkeypatch):
    url, reales = "/api/sesion/invitado", partidos.OUTPUTS
    monkeypatch.delenv("VETA_DEMO", raising=False)
    invitado = usuarios_repo.crear_usuario("invitado", "Invitado", "viewer", CLAVE)
    assert cliente.get(url).json() is False and cliente.post(url).status_code == 404
    monkeypatch.setenv("VETA_DEMO", "1")
    assert cliente.get(url).json() is False and cliente.post(url).status_code == 404   # hay partidos reales
    for tiempo in ("t1", "t2"):
        (reales / f"p_{tiempo}_coords_field.parquet").rename(reales / f"demo_{tiempo}_coords_field.parquet")
    assert cliente.get(url).json() is True
    assert cliente.post(url).json()["permisos"] == ["ver_semaforo"]
    assert cliente.get("/api/partidos").status_code == 200
    assert cliente.post("/api/partidos/demo_t1/paradas/alternar", json={"t": 1}).status_code == 403
    usuarios_repo.cambiar_rol(invitado["id"], "analyst")   # con otro rol no se entra sin contraseña
    assert cliente.post(url).status_code == 404


def test_ingreso_bloqueado(cliente):
    mal = {"usuario": "analyst", "contrasena": "otra"}
    assert [cliente.post("/api/sesion", json=mal).status_code for _ in range(6)] == [401] * 5 + [429]


def test_la_sesion_vence_y_un_usuario_desactivado_queda_afuera(cliente):
    _ingresar(cliente)
    abierta = next(iter(sesion._sesiones.values()))
    abierta["ultima"] -= 31 * 60
    assert cliente.get("/api/sesion").status_code == 401
    assert registro_repo.listar()[0]["accion"] == "sesion_vencida"
    _ingresar(cliente)
    usuarios_repo.cambiar_activo(usuarios_repo.obtener_por_usuario("analyst")["id"], False)
    assert cliente.get("/api/partidos").status_code == 401


def test_partidos(cliente):
    _ingresar(cliente, "viewer")
    assert cliente.get("/api/partidos").json() == [{"nombre": "Uno vs Otro", "tiempos": [
        {"match_name": "p_t1", "tiempo": 1, "tiene_video": True},
        {"match_name": "p_t2", "tiempo": 2, "tiene_video": False}]}]


def test_posiciones(cliente):
    _ingresar(cliente, "viewer")
    p = cliente.get("/api/partidos/p_t1/posiciones").json()
    api.Posiciones.model_validate(p)   # la respuesta va sin validar: que cumpla el contrato
    assert (p["medidas"]["ancho"], p["duracion"], p["arqueros"]) == (75, 0.12, [9])
    assert (p["tiempos"], p["desde"]) == ([0, 0.12], [0, 3, 4])   # la fila sin posición no va
    assert (p["track"], p["x"], p["y"]) == ([1, 2, -1, 1], [5000, 2012, 3000, 5050], [1000, 6000, 3000, 1000])
    assert [p["grupos"][g] for g in p["grupo"]] == [
        {"clase": "player", "equipo": "home"}, {"clase": "player", "equipo": "away"},
        {"clase": "ball", "equipo": None}, {"clase": "player", "equipo": "home"}]
    assert p["en_video"] is None   # el video marcado ya trae las cajas: dibujar encima las duplicaría


def test_el_video_limpio_tiene_prioridad_y_lleva_marcas(cliente):
    partidos.video_limpio("p_t1").write_bytes(b"sin cajas")
    _ingresar(cliente, "viewer")
    assert cliente.get("/api/partidos/p_t1/video").content == b"sin cajas"
    p = cliente.get("/api/partidos/p_t1/posiciones").json()
    api.Posiciones.model_validate(p)
    assert p["en_video"] == {"x": [700, 300, 500, 706], "pies": [140, 260, 156, 141], "alto": [40, 60, 6, 40]}


def test_video_por_tramos(cliente):
    _ingresar(cliente, "viewer")
    r = cliente.get("/api/partidos/p_t1/video", headers={"Range": "bytes=100-199"})
    assert (r.status_code, r.content) == (206, VIDEO[100:200])
    assert cliente.get("/api/partidos/p_t2/video").status_code == 404


@pytest.mark.parametrize("nombre", ["otro", "..%2f..%2fdb%2fanalizador", "p_t1%2f..%2fp_t1"])
def test_solo_partidos_procesados(cliente, nombre):
    _ingresar(cliente)
    for que in ("video", "posiciones", "eventos"):
        assert cliente.get(f"/api/partidos/{nombre}/{que}").status_code == 404


def test_taguear_corregir_y_borrar(cliente):
    _ingresar(cliente)
    assert [t["nombre"] for t in cliente.get("/api/tipos-evento?equipo=home").json()][0] == "Presión"
    url = "/api/partidos/p_t1/eventos"
    nuevo = cliente.post(url, json={"tipo": "Presión", "equipo": "home", "t": 2})
    assert nuevo.status_code == 201
    assert nuevo.json() == {"id": 1, "tipo": "Presión", "equipo": "home", "t": 2, "inicio": 0, "fin": 12,
                            "autor": "analyst", "emoji": None}
    assert cliente.put(f"{url}/1", json={"tipo": "Salida", "equipo": "away", "t": 50}).json()["inicio"] == 45
    assert cliente.delete("/api/partidos/p_t2/eventos/1").status_code == 404   # es de otro video
    assert cliente.delete(f"{url}/1").status_code == 204
    assert cliente.get(url).json() == []
    assert [f["accion"] for f in registro_repo.listar(2)] == ["evento_borrado", "evento_editado"]


def test_juego_detenido(cliente):
    _ingresar(cliente)
    url = "/api/partidos/p_t1/paradas"
    assert cliente.post(f"{url}/alternar", json={"t": 60}).json() == {"id": 1, "inicio": 60, "fin": None, "autor": "analyst"}
    assert cliente.post(f"{url}/alternar", json={"t": 75}).json()["fin"] == 75
    assert cliente.delete(f"{url}/1").status_code == 204
    assert cliente.get(url).json() == []


@pytest.mark.parametrize("rol", ["coach", "viewer"])
def test_quien_no_taguea_solo_mira(cliente, rol):
    _ingresar(cliente, rol)
    url = "/api/partidos/p_t1"
    assert cliente.get(f"{url}/eventos").status_code == 200
    evento = {"tipo": "Presión", "equipo": "home", "t": 2}
    assert cliente.post(f"{url}/eventos", json=evento).status_code == 403
    assert cliente.put(f"{url}/eventos/1", json=evento).status_code == 403
    assert cliente.delete(f"{url}/eventos/1").status_code == 403
    assert cliente.post(f"{url}/paradas/alternar", json={"t": 1}).status_code == 403
    assert cliente.delete(f"{url}/paradas/1").status_code == 403


@pytest.mark.parametrize("malo", [{"tipo": "Inventado"}, {"equipo": "otro"}, {"t": -1}, {"t": 1e9}, {"t": None}])
def test_entrada_invalida(cliente, malo):
    _ingresar(cliente)
    r = cliente.post("/api/partidos/p_t1/eventos", json={"tipo": "Presión", "equipo": "home", "t": 2} | malo)
    assert r.status_code == 422
