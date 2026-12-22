import json

import cv2
import numpy as np
import pandas as pd
import pytest

from src.homography.calibrate import apply_homography, puntos_referencia
from src.homography.medidas_cancha import medidas_de_df, offset_medialuna


def test_puntos_de_referencia_reglamentarios():
    p = puntos_referencia()
    assert p["esquina_inf_der"] == (105, 68)
    assert p["penal_izq"] == (11, 34)
    assert p["poste_sup_izq"][1] < p["poste_inf_izq"][1]   # "sup" es la banda lejana, y menor
    assert offset_medialuna(None) == pytest.approx(7.31, abs=0.01)


def test_puntos_de_referencia_de_un_estadio():
    assert puntos_referencia({"largo": 102, "ancho": 75})["centro_cancha"] == (51, 37.5)


def test_aplicar_calibracion(tmp_path):
    """De píxeles a metros con una perspectiva conocida: posiciones, descarte
    de lo que cae afuera de la cancha y medidas del estadio en el parquet."""
    medidas = {"largo": 102.0, "ancho": 75.0}
    ref = puntos_referencia(medidas)
    metros = np.float32([ref[k] for k in ("esquina_sup_izq", "esquina_sup_der", "esquina_inf_der", "esquina_inf_izq")])
    pixeles = np.float32([(600, 200), (1300, 200), (1900, 900), (20, 900)])
    H = cv2.getPerspectiveTransform(pixeles, metros)

    reales = np.float32([(51, 37.5), (10, 5), (51, 95)])   # el último, afuera
    px = cv2.perspectiveTransform(reales.reshape(-1, 1, 2), np.linalg.inv(H)).reshape(-1, 2)
    coords = tmp_path / "clip_coords.parquet"
    pd.DataFrame({"frame": 0, "time_sec": 0.0, "track_id": [1, 2, 3], "class_name": "player",
                  "cx": px[:, 0], "feet_y": px[:, 1]}).to_parquet(coords)
    calibracion = tmp_path / "clip_homography.json"
    calibracion.write_text(json.dumps({"video": "no_existe.mp4", "homography_matrix": H.tolist(),
                                       "medidas_cancha": medidas}))

    df = pd.read_parquet(apply_homography(coords, calibracion))
    assert list(df["track_id"]) == [1, 2]
    assert df[["field_x", "field_y"]].to_numpy() == pytest.approx(reales[:2], abs=0.02)
    assert medidas_de_df(df)["ancho"] == 75
