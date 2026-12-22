"""El control entre los dos tiempos encuentra el parquet del otro tiempo."""
import pandas as pd
import pytest

from src import partidos
from src.analysis.lados import control_entre_tiempos
from src.db import partido_repo


def _tiempo(x_home: float, x_away: float) -> pd.DataFrame:
    filas = [{"frame": s, "time_sec": float(s), "track_id": t, "class_name": "player", "team": equipo,
              "field_x": x, "field_y": 30.0 + t}
             for s in range(300) for t, equipo, x in ((1, "home", x_home), (2, "away", x_away))]
    return pd.DataFrame(filas)


@pytest.mark.parametrize("x_home, x_away, ok", [(70.0, 35.0, True), (35.0, 70.0, False)])
def test_detecta_si_los_equipos_no_cambiaron_de_lado(base, tmp_path, monkeypatch, x_home, x_away, ok):
    monkeypatch.setattr(partidos, "OUTPUTS", tmp_path)
    partido_repo.init_partidos_table()
    partido_repo.set_tiempo("p_t1", "Uno vs Otro", 1)
    partido_repo.set_tiempo("p_t2", "Uno vs Otro", 2)
    _tiempo(35.0, 70.0).to_parquet(tmp_path / "p_t1_coords_field.parquet")
    control = control_entre_tiempos("p_t2", _tiempo(x_home, x_away))
    assert control is not None, "no encontró el otro tiempo: el control quedaría desactivado sin avisar"
    assert control["ok"] is ok
