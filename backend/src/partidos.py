"""
Qué partidos hay procesados y dónde están sus archivos
=======================================================
Un video está procesado si tiene <nombre>_coords_field.parquet en
data/outputs/ (lo genera calibrate.py --apply). Los que son un tiempo de un
partido registrado (backend/scripts/partidos.py) se agrupan; cada tiempo sigue
siendo un video propio. Lo usan el dashboard y la API.
"""
from pathlib import Path

from src.db import partido_repo

ROOT = Path(__file__).resolve().parents[2]
OUTPUTS = ROOT / "data" / "outputs"
PREFIJO_DEMO = "demo_"   # los del partido simulado (backend/scripts/crear_demo.py)


def procesados() -> dict[str, Path]:
    """{match_name: parquet en metros}."""
    return {f.stem.replace("_coords_field", ""): f for f in sorted(OUTPUTS.glob("*_field.parquet"))}


def video_anotado(match_name: str) -> Path:
    return OUTPUTS / f"{match_name}_tracked.mp4"


def video_limpio(match_name: str) -> Path:
    """Sin cajas: la interfaz dibuja las marcas encima."""
    return OUTPUTS / f"{match_name}_limpio.mp4"


def video_para_ver(match_name: str) -> Path:
    """El limpio o, si el partido se procesó antes de que existiera, el anotado."""
    limpio = video_limpio(match_name)
    return limpio if limpio.is_file() else video_anotado(match_name)


def listar() -> list[dict]:
    """[{"nombre", "tiempos": [{"match_name", "tiempo"}]}]: primero los
    partidos registrados y después los videos sueltos (un solo elemento, con
    `tiempo` None)."""
    videos = procesados()
    partido_repo.init_partidos_table()
    registrados = {nombre: [{"match_name": t["match_name"], "tiempo": t["tiempo"]}
                            for t in tiempos if t["match_name"] in videos]
                   for nombre, tiempos in partido_repo.list_partidos().items()}
    agrupados = {t["match_name"] for tiempos in registrados.values() for t in tiempos}
    return ([{"nombre": n, "tiempos": registrados[n]} for n in sorted(registrados) if registrados[n]]
            + [{"nombre": n, "tiempos": [{"match_name": n, "tiempo": None}]}
               for n in sorted(videos) if n not in agrupados])
