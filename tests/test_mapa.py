"""El mapa se tiene que ver como el video: la banda lejana (field_y = 0) arriba."""
import pandas as pd
import pytest

from components import map_view, player_stats_view

MEDIDAS = {"largo": 102.0, "ancho": 75.0}


@pytest.fixture
def figuras(monkeypatch):
    """Junta las figuras que se mandan a dibujar."""
    dibujadas = []
    for vista in (map_view, player_stats_view):
        monkeypatch.setattr(vista.st, "plotly_chart", lambda fig, **_: dibujadas.append(fig))
    return dibujadas


def _banda_lejana_arriba(fig):
    abajo, arriba = fig.layout.yaxis.range
    return arriba < 0 and abajo > MEDIDAS["ancho"]


def test_mapa_de_la_mesa_tactica(figuras):
    df = pd.DataFrame({"frame": [0], "time_sec": [0.0], "track_id": [1], "class_name": ["player"],
                       "field_x": [50.0], "field_y": [10.0], "team": ["home"]})
    df.attrs["medidas_cancha"] = MEDIDAS
    map_view.render_map(df, 0.0)
    assert _banda_lejana_arriba(figuras[0])


FILA = {"track_id": 1, "equipo": "home", "zona": "defensa", "pos_promedio_x": 20.0, "pos_promedio_y": 10.0,
        "rango_x": 5.0, "rango_y": 5.0}


def test_mini_cancha_de_la_ficha():
    assert _banda_lejana_arriba(player_stats_view._mini_cancha(pd.Series(FILA), MEDIDAS))


def test_mapa_de_posiciones(figuras):
    player_stats_view._render_mapa_posiciones(pd.DataFrame([FILA]), MEDIDAS)
    assert _banda_lejana_arriba(figuras[0])
