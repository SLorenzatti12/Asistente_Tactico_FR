"""El dashboard real: abre todas sus vistas con cada rol y sirve los videos.

Corre en otro proceso y sobre una copia del proyecto, para no escribir en la
base ni en las salidas de quien lo ejecuta."""
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from urllib.error import URLError

import pytest

from conftest import ROOT

RECORRIDO = """
import sys
sys.path[:0] = ["backend", "frontend/app"]
from streamlit.testing.v1 import AppTest
from src.db import usuarios_repo as repo

repo.init_usuarios_table()
for rol in repo.ROLES:
    usuario = repo.crear_usuario(rol, rol, rol, "clave-de-prueba")
    at = AppTest.from_file("frontend/app/main.py", default_timeout=120)
    at.session_state["usuario_id"] = usuario["id"]
    at.run()
    assert len(at.segmented_control(key="vista").options) == 5
    for vista in ("analisis", "jugadores", "patrones", "clips", "semaforo"):
        at.session_state["vista"] = vista
        at.run()
        assert not at.exception, (rol, vista, at.exception)
        assert at.segmented_control(key="vista").value == vista
        assert not at.error, (rol, vista, at.error)
print("recorrido completo")
"""


@pytest.fixture
def copia(tmp_path):
    for carpeta in ("backend", "frontend"):
        shutil.copytree(ROOT / carpeta, tmp_path / carpeta, ignore=shutil.ignore_patterns("static", "__pycache__", "node_modules", "dist"))
    (tmp_path / "frontend" / "app" / "static").mkdir()
    (tmp_path / "data" / "outputs").mkdir(parents=True)
    return tmp_path


def test_todas_las_vistas_con_cada_rol(copia):
    (copia / "recorrido.py").write_text(RECORRIDO)
    for script in ("backend/scripts/make_sample_parquet.py", "recorrido.py"):
        r = subprocess.run([sys.executable, script], cwd=copia, capture_output=True, text=True, timeout=600)
        assert r.returncode == 0, r.stderr[-3000:]
    assert "recorrido completo" in r.stdout


def test_el_servidor_entrega_un_tramo_de_video(copia):
    """Adelantar el video pide un tramo (206). Con otra versión de starlette
    respondía 500 (ver backend/requirements.txt)."""
    (copia / "frontend" / "app" / "static" / "prueba.mp4").write_bytes(bytes(range(256)) * 40)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    servidor = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "frontend/app/main.py", "--server.port", str(puerto),
         "--server.headless", "true"], cwd=copia, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pedido = urllib.request.Request(f"http://localhost:{puerto}/app/static/prueba.mp4",
                                    headers={"Range": "bytes=100-199"})
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen(pedido, timeout=5) as r:
                    assert r.status == 206
                    assert r.read() == (bytes(range(256)) * 40)[100:200]
                return
            except (URLError, ConnectionError) as e:
                if hasattr(e, "code"):   # respondió, pero con error
                    raise
                time.sleep(0.5)
        pytest.fail("el dashboard no levantó en 30 s")
    finally:
        servidor.terminate()
        servidor.wait()
