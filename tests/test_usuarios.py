import sqlite3

import pytest

from src.db import usuarios_repo as repo

CLAVE = "clave-de-prueba"


def test_permisos_por_rol():
    permitidos = {p: {r for r in repo.ROLES if repo.puede(r, p)} for p in repo.PERMISOS["admin"]}
    assert permitidos == {
        "taguear": {"admin", "analyst"},
        "gestionar_partido": {"admin", "analyst"},
        "gestionar_plantel": {"admin", "analyst"},
        "calificar_semaforo": {"admin", "coach"},
        "revisar_patrones": {"admin", "analyst", "coach"},
        "ver_semaforo": {"admin", "analyst", "coach", "viewer"},
        "administrar_usuarios": {"admin"},
    }
    assert not repo.puede(None, "ver_semaforo")


def test_ingreso_y_contrasena_nunca_en_claro(base):
    repo.crear_usuario("ana", "Ana", "analyst", CLAVE)
    assert repo.verificar("ana", "otra-clave") is None
    assert repo.verificar("ana", CLAVE)["rol"] == "analyst"
    assert CLAVE not in "\n".join(sqlite3.connect(base).iterdump())


def test_bloqueo_por_intentos_fallidos(base):
    repo.crear_usuario("ana", "Ana", "analyst", CLAVE)
    for _ in range(repo.MAX_INTENTOS_FALLIDOS):
        assert repo.verificar("ana", "otra-clave") is None
    with pytest.raises(repo.IngresoBloqueado):
        repo.verificar("ana", CLAVE)


def test_siempre_queda_un_administrador(base):
    admin = repo.crear_usuario("jefe", "Jefe", "admin", CLAVE)
    with pytest.raises(ValueError):
        repo.cambiar_rol(admin["id"], "viewer")
    with pytest.raises(ValueError):
        repo.cambiar_activo(admin["id"], False)
