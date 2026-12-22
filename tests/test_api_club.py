"""Semáforo, plantel, equipos, usuarios y botones de tagueo por la API."""
import pytest

from src.db import registro_repo, usuarios_repo
from test_api import CLAVE, _ingresar, cliente  # noqa: F401 — el fixture


def _con_plantel(c):
    _ingresar(c, "admin")
    equipo = c.post("/api/equipos", json={"nombre": " Primera "}).json()
    ruta = f"/api/equipos/{equipo['id']}/plantel"
    assert c.post(ruta, json={"apellido": "Pérez", "nombre": "Juan", "dorsal": 9}).status_code == 204
    assert c.put("/api/partidos/p_t1/equipo", json={"equipo_id": equipo["id"]}).status_code == 204
    return ruta, c.get(ruta).json()[0]


def test_plantel_alta_correccion_baja_y_registro(cliente):  # noqa: F811
    ruta, juan = _con_plantel(cliente)
    assert juan == {"id": juan["id"], "apellido": "Pérez", "nombre": "Juan", "dorsal": 9}
    assert cliente.post("/api/equipos", json={"nombre": "Primera"}).status_code == 409
    assert cliente.put(f"{ruta}/{juan['id']}", json={"apellido": "Pérez", "nombre": "Juan", "dorsal": None}).status_code == 204
    assert cliente.get(ruta).json()[0]["dorsal"] is None
    assert cliente.put(f"/api/equipos/99/plantel/{juan['id']}", json={"apellido": "Otro"}).status_code == 404
    assert cliente.delete(f"{ruta}/{juan['id']}").status_code == 204
    assert cliente.get(ruta).json() == []
    assert [r["accion"] for r in registro_repo.listar()][:4] == [
        "plantel_baja", "plantel_edicion", "plantel_alta", "equipo_creado"]


@pytest.mark.parametrize("malo", [{"apellido": ""}, {"apellido": "   "}, {"apellido": "X", "dorsal": 100},
                                  {"apellido": "X" * 61}, {}])
def test_jugador_invalido(cliente, malo):  # noqa: F811
    ruta, _ = _con_plantel(cliente)
    assert cliente.post(ruta, json=malo).status_code == 422


def test_importar_csv(cliente):  # noqa: F811
    ruta, _ = _con_plantel(cliente)
    csv = "Apellido;Nombre;Dorsal\nPÉREZ;juan;9\nGómez;Luis;\nGómez;Luis;4\nDíaz;Ana;200\n;Sin apellido;3\nRuiz;Leo;x\n"
    r = cliente.post(f"{ruta}/csv", json={"contenido": csv}).json()
    assert (r["agregados"], r["repetidos"], len(r["errores"])) == (1, 2, 3)
    assert [j["apellido"] for j in cliente.get(ruta).json()] == ["Gómez", "Pérez"]
    for malo in ("", "nombre\nJuan\n", "una sola columna"):
        r = cliente.post(f"{ruta}/csv", json={"contenido": malo})
        assert r.status_code == 409 and "CSV" in r.json()["detail"], malo


def test_semaforo_es_uno_por_partido_y_cada_funcion_carga_su_columna(cliente):  # noqa: F811
    _, juan = _con_plantel(cliente)
    base = f"/api/partidos/p_t1/semaforo/{juan['id']}"
    r = cliente.put(f"{base}/valoracion", json={"valor": "destacado"})
    assert r.status_code == 403 and "función" in r.json()["detail"]   # el admin no tiene función
    usuarios_repo.cambiar_funcion(usuarios_repo.obtener_por_usuario("coach")["id"], "dt")
    _ingresar(cliente, "coach")
    assert cliente.put(f"{base}/valoracion", json={"valor": "destacado"}).status_code == 204
    assert cliente.put(f"{base}/minutos", json={"minutos": 90}).status_code == 204
    s = cliente.get("/api/partidos/p_t2/semaforo").json()   # el otro tiempo: la misma planilla y el mismo equipo
    assert s["dos_tiempos"] and s["equipo"]["nombre"] == "Primera"
    fila = s["jugadores"][0]
    assert (fila["dt"]["valor"], fila["dt"]["autor"], fila["ayudante"], fila["minutos"]["valor"]) == (
        "destacado", "coach", None, 90)
    assert {h["que"] for h in s["historial"]} == {"dt", "minutos"}
    assert cliente.put(f"{base}/valoracion", json={"valor": None}).status_code == 204
    assert cliente.get("/api/partidos/p_t1/semaforo").json()["jugadores"][0]["dt"] is None
    assert cliente.put(f"{base}/minutos", json={"minutos": 131}).status_code == 422
    assert cliente.put("/api/partidos/p_t1/semaforo/999/minutos", json={"minutos": 1}).status_code == 404


@pytest.mark.parametrize("rol, puede", [
    ("analyst", {"plantel", "equipo", "botones"}), ("coach", {"minutos"}), ("viewer", set())])
def test_permisos(cliente, rol, puede):  # noqa: F811
    ruta, juan = _con_plantel(cliente)
    _ingresar(cliente, rol)
    pedidos = {
        "plantel": ("post", ruta, {"apellido": "Nuevo"}),
        "equipo": ("put", "/api/partidos/p_t1/equipo", {"equipo_id": int(ruta.split("/")[3])}),
        "botones": ("post", "/api/tipos-evento", {"nombre": "Córner corto"}),
        "minutos": ("put", f"/api/partidos/p_t1/semaforo/{juan['id']}/minutos", {"minutos": 10}),
        "usuarios": ("get", "/api/usuarios", None), "registro": ("get", "/api/registro", None),
        "crear": ("post", "/api/usuarios", {"usuario": "x", "nombre": "x", "rol": "admin", "contrasena": CLAVE}),
    }
    for nombre, (metodo, url, cuerpo) in pedidos.items():
        estado = cliente.request(metodo, url, json=cuerpo).status_code
        assert (estado < 300) if nombre in puede else (estado == 403), (rol, nombre, estado)
    assert cliente.get("/api/partidos/p_t1/semaforo").status_code == 200


def test_usuarios(cliente):  # noqa: F811
    _ingresar(cliente, "admin")
    nueva = {"usuario": "dt", "nombre": "El DT", "rol": "coach", "funcion": "dt", "contrasena": CLAVE}
    dt = cliente.post("/api/usuarios", json=nueva).json()
    assert dt["funcion"] == "dt" and "hash_contrasena" not in dt
    assert cliente.post("/api/usuarios", json=nueva).status_code == 409
    assert cliente.post("/api/usuarios", json={**nueva, "usuario": "z", "contrasena": "corta"}).status_code == 409
    assert cliente.put(f"/api/usuarios/{dt['id']}", json={"rol": "viewer", "funcion": None, "activo": False}).status_code == 204
    despues = next(u for u in cliente.get("/api/usuarios").json() if u["id"] == dt["id"])
    assert (despues["rol"], despues["funcion"], despues["activo"]) == ("viewer", None, False)
    yo = usuarios_repo.obtener_por_usuario("admin")["id"]
    for cambio in ({"rol": "viewer", "activo": True}, {"rol": "admin", "activo": False}):
        assert cliente.put(f"/api/usuarios/{yo}", json={"funcion": None, **cambio}).status_code == 409
    assert cliente.put(f"/api/usuarios/{yo}", json={"rol": "admin", "funcion": "coordinador", "activo": True}).status_code == 204
    assert "Usuario desactivado" in [r["accion"] for r in cliente.get("/api/registro").json()]


def test_cambiar_contrasena_cierra_las_otras_sesiones(cliente):  # noqa: F811
    _ingresar(cliente, "viewer")
    otra = dict(cliente.cookies)
    _ingresar(cliente, "viewer")
    ruta = "/api/sesion/contrasena"
    assert cliente.put(ruta, json={"actual": "mal", "nueva": "otra-clave-larga"}).status_code == 409
    assert cliente.put(ruta, json={"actual": CLAVE, "nueva": "corta"}).status_code == 409
    assert cliente.put(ruta, json={"actual": CLAVE, "nueva": "otra-clave-larga"}).status_code == 204
    assert cliente.get("/api/sesion").status_code == 200
    cliente.cookies.clear()
    assert cliente.get("/api/sesion", cookies=otra).status_code == 401
    # El administrador pone otra: se cierran todas las de ese usuario.
    assert cliente.post("/api/sesion", json={"usuario": "viewer", "contrasena": "otra-clave-larga"}).status_code == 200
    abierta = dict(cliente.cookies)
    _ingresar(cliente, "admin")
    id_ = usuarios_repo.obtener_por_usuario("viewer")["id"]
    assert cliente.put(f"/api/usuarios/{id_}/contrasena", json={"contrasena": "puesta-por-admin"}).status_code == 204
    cliente.cookies.clear()
    assert cliente.get("/api/sesion", cookies=abierta).status_code == 401


def test_botones_de_tagueo(cliente):  # noqa: F811
    _ingresar(cliente)
    ruta = "/api/tipos-evento"
    assert cliente.post(ruta, json={"nombre": "Contra", "emoji": "⚡", "alcance": "home"}).status_code == 204
    assert cliente.post(ruta, json={"nombre": "Contra"}).status_code == 409
    locales = cliente.get(f"{ruta}?equipo=home").json()
    contra = locales[-1]
    assert (contra["nombre"], contra["alcance"]) == ("Contra", "home")
    assert "Contra" not in [t["nombre"] for t in cliente.get(f"{ruta}?equipo=away").json()]
    ids = [contra["id"], *(t["id"] for t in locales[:-1])]
    assert cliente.put(f"{ruta}/orden", json={"equipo": "home", "ids": ids}).status_code == 204
    assert [t["id"] for t in cliente.get(f"{ruta}?equipo=home").json()] == ids
    assert cliente.put(f"{ruta}/orden", json={"equipo": "home", "ids": ids[1:]}).status_code == 409
    assert cliente.put(f"{ruta}/{contra['id']}", json={"nombre": "Contragolpe", "alcance": "both"}).status_code == 204
    assert "Contragolpe" in [t["nombre"] for t in cliente.get(f"{ruta}?equipo=away").json()]
    cliente.post("/api/partidos/p_t1/eventos", json={"tipo": "Contragolpe", "equipo": "home", "t": 5})
    assert cliente.delete(f"{ruta}/{contra['id']}").status_code == 204
    assert cliente.delete(f"{ruta}/{contra['id']}").status_code == 404
    assert cliente.get("/api/partidos/p_t1/eventos").json()[0]["tipo"] == "Contragolpe"   # el historial queda
