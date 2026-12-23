"""Publicar un partido y el partido simulado. La instalación completa la prueba tests/despliegue.sh."""
import importlib.util
import shutil
import sqlite3
import sys

import pytest

from conftest import ROOT
from src import partidos
from src.analysis import momentos
from src.analysis.tactical_patterns import criterios_completos
from src.db import partido_repo


def _script(nombre):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / "backend" / "scripts" / f"{nombre}.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture
def publicar(base, tmp_path, monkeypatch):
    """publicar(partido) → el código de salida. `ssh` y `docker` corren el comando acá, en una copia que hace de servidor."""
    laptop, servidor, bin_ = tmp_path / "laptop", tmp_path / "ser vidor", tmp_path / "bin"
    for carpeta in (laptop, servidor / "data" / "outputs", bin_):
        carpeta.mkdir(parents=True)
    shutil.copytree(ROOT / "backend", servidor / "backend", ignore=shutil.ignore_patterns("__pycache__"))
    for nombre, guion in {"ssh": 'exec sh -c "$2"', "docker": 'shift 4; exec "$@"', "python3": f'exec "{sys.executable}" "$@"'}.items():
        (bin_ / nombre).write_text(f"#!/bin/sh\n{guion}\n")
        (bin_ / nombre).chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:/usr/bin:/bin")
    monkeypatch.setattr(partidos, "OUTPUTS", laptop)

    def _publicar(partido):
        monkeypatch.setattr(sys, "argv", ["publicar.py", partido, "--servidor", "x@y", "--carpeta", str(servidor)])
        try:
            _script("publicar").main()
        except SystemExit as e:
            return e.code
    _publicar.laptop, _publicar.servidor = laptop, servidor
    return _publicar


def test_publicar(publicar):
    partido_repo.init_partidos_table()
    for i in (1, 2):
        (publicar.laptop / f"p_t{i}_coords_field.parquet").write_bytes(b"posiciones %d" % i)
        partido_repo.set_tiempo(f"p_t{i}", "Uno vs 'Otro' $1", i)
    (publicar.laptop / "p_t1_tracked.mp4").write_bytes(b"con cajas")
    (publicar.laptop / "p_t1_limpio.mp4").write_bytes(b"video")
    assert publicar("Uno vs 'Otro' $1") is None
    llegaron = publicar.servidor / "data" / "outputs"
    assert {f.name: f.read_bytes() for f in llegaron.iterdir()} == {
        "p_t1_coords_field.parquet": b"posiciones 1", "p_t2_coords_field.parquet": b"posiciones 2", "p_t1_limpio.mp4": b"video"}
    alta = sqlite3.connect(publicar.servidor / "data" / "db" / "analizador.sqlite").execute(
        "SELECT match_name, partido, tiempo FROM partido_tiempos ORDER BY tiempo").fetchall()
    assert alta == [("p_t1", "Uno vs 'Otro' $1", 1), ("p_t2", "Uno vs 'Otro' $1", 2)]


def test_si_la_subida_se_corta_no_rompe_lo_publicado(publicar, tmp_path):
    (publicar.laptop / "suelto_coords_field.parquet").write_bytes(b"x" * 300_000)
    antes = publicar.servidor / "data" / "outputs" / "suelto_coords_field.parquet"
    antes.write_bytes(b"el que estaba")
    (tmp_path / "bin" / "ssh").write_text('#!/bin/sh\nhead -c 100000 | sh -c "$2"\n')
    assert "No se publicó" in publicar("suelto")
    assert [f.name for f in antes.parent.iterdir()] == [antes.name] and antes.read_bytes() == b"el que estaba"


def test_publicar_un_partido_que_no_esta(publicar):
    assert "No hay ningún video procesado" in publicar("otro")


@pytest.mark.parametrize("tiempo", [1, 2])
def test_el_partido_simulado_tiene_momentos_para_mostrar(tiempo):
    demo = _script("crear_demo")
    _, df = demo.simular(tiempo)
    encontrados, _, avisos = momentos.calcular(df, criterios_completos(), paradas=tuple(demo.PARADAS[tiempo]))
    assert len(encontrados) >= 1 and not avisos
    assert df["field_x"].between(0, 105).all() and df["field_y"].between(0, 68).all()
    assert df["cx"].between(0, demo.W).all() and df["feet_y"].between(0, demo.H).all() and (df["y1"] < df["feet_y"]).all()
