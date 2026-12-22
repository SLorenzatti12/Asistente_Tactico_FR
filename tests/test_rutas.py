"""Backend, scripts e interfaz usan la misma carpeta data/, la de la raíz."""
import importlib
from pathlib import Path

from conftest import ROOT


def test_todos_usan_la_misma_base():
    modulos = [f"src.db.{p.stem}" for p in (ROOT / "backend" / "src" / "db").glob("*.py")]
    rutas = {m: importlib.import_module(m).DB_PATH for m in modulos
             if hasattr(importlib.import_module(m), "DB_PATH")}
    assert len(rutas) >= 12
    assert set(rutas.values()) == {ROOT / "data" / "db" / "analizador.sqlite"}, rutas


def test_salidas_y_calibraciones():
    from src import partidos
    from src.db import respaldo
    from src.homography import calibrate
    from src.utils import procedencia
    assert partidos.OUTPUTS == calibrate.OUTPUTS == respaldo.DIR_OUTPUTS == ROOT / "data" / "outputs"
    assert respaldo.DIR_CALIBRACION == ROOT / "data" / "calibracion"
    assert procedencia.ROOT == ROOT and Path(procedencia.ROOT / ".gitignore").is_file()
