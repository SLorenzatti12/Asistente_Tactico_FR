import numpy as np
import pandas as pd
import pytest

from components.map_view import _block_metrics
from src.analysis.player_stats import compute_player_stats, filter_noise, infer_formation_zones


def _jugadores(puntos):
    return pd.DataFrame(puntos, columns=["field_x", "field_y"], dtype=float)


def _track(track_id, xs, dt=0.1):
    n = len(xs)
    return pd.DataFrame({"frame": range(n), "time_sec": np.arange(n) * dt, "track_id": track_id,
                         "class_name": "player", "field_x": xs, "field_y": 30.0})


def test_bloque_rectangular():
    m = _block_metrics(_jugadores([(20, 10), (50, 10), (20, 50), (50, 50), (35, 30)]))
    assert (m["profundidad"], m["amplitud"], m["area"]) == (30, 40, 1200)
    assert (m["cx"], m["cy"], m["n"]) == (35, 30, 5)
    assert m["dispersion"] == pytest.approx(20)   # cuatro esquinas a 25 m y uno en el centro


def test_bloque_descarta_un_punto_disparado():
    linea = [(30, 10), (31, 20), (32, 30), (33, 40), (34, 50)]
    assert _block_metrics(_jugadores(linea + [(300, 30)]))["profundidad"] == 4


def test_bloque_necesita_dos_jugadores():
    assert _block_metrics(_jugadores([(20, 10)])) is None


def test_distancia_y_velocidad_de_un_track():
    fila = compute_player_stats(_track(7, np.linspace(10, 60, 101))).iloc[0]   # 50 m en 10 s
    assert fila["distancia_total_m"] == pytest.approx(50, abs=1)
    assert fila["velocidad_prom_ms"] == pytest.approx(5, abs=0.2)
    assert fila["velocidad_max_ms"] == pytest.approx(5, abs=0.1)


def test_track_corto_no_informa_velocidad_maxima():
    assert np.isnan(compute_player_stats(_track(7, np.linspace(10, 12, 20))).iloc[0]["velocidad_max_ms"])


def test_filtro_de_ruido():
    xs = np.linspace(10, 20, 50)
    xs[25] = 90   # salto imposible de la homografía
    limpio = filter_noise(pd.concat([_track(1, xs), _track(2, [40.0] * 5)]))
    assert set(limpio["track_id"]) == {1}
    assert len(limpio) == 49 and limpio["field_x"].max() == 20


def test_zonas_segun_el_largo_de_la_cancha():
    stats = pd.DataFrame({"pos_promedio_x": [10.0, 34.5, 90.0]})
    assert list(infer_formation_zones(stats, 102)["zona"]) == ["defensa", "mediocampo", "ataque"]
    assert infer_formation_zones(stats, 105)["zona"][1] == "defensa"
