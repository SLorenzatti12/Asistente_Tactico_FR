"""Rutas de import y base de datos aislada para todos los tests."""
import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "frontend" / "app")]   # los componentes hacen `from theme import ...`


@pytest.fixture
def base(tmp_path, monkeypatch):
    """Base SQLite vacía: ningún test toca data/db/analizador.sqlite."""
    from src.db import eventos_repo, usuarios_repo

    ruta = tmp_path / "prueba.sqlite"
    for archivo in (ROOT / "backend" / "src" / "db").glob("*.py"):   # todos, también los que se agreguen
        modulo = importlib.import_module(f"src.db.{archivo.stem}")
        if hasattr(modulo, "DB_PATH"):
            monkeypatch.setattr(modulo, "DB_PATH", ruta)
    monkeypatch.setenv("ANALIZADOR_DIR_RESPALDOS", str(tmp_path / "respaldos"))
    eventos_repo.init_db()
    usuarios_repo.init_usuarios_table()
    return ruta
