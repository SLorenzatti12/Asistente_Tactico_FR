"""
Datos de la landing, a partir del partido simulado
==================================================
    python3 backend/scripts/crear_demo.py                       # en una copia del proyecto, si data/ no lo tiene
    python3 landing/herramientas/exportar.py <carpeta data/>    # → landing/src/datos.json

Se niega a exportar otro partido: en los reales hay personas, y la landing es pública.
"""
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "backend"))
from src.analysis.bloque import jugadores_de_campo, medir_bloque  # noqa: E402

VIDEO, HZ, PASO = "demo_t1", 4, 1.5   # PASO: segundos entre barras de la veta


def main(data: Path) -> None:
    df = pd.read_parquet(data / "outputs" / f"{VIDEO}_coords_field.parquet")
    db = sqlite3.connect(data / "db" / "analizador.sqlite")
    duracion = float(df["time_sec"].max())
    t = np.arange(0, duracion, 1 / HZ)
    gente = []
    for n in range(2, 24):          # en la simulación, el número cambia sumando 40: es la misma persona
        suyo = df[df["track_id"].isin([n, n + 40])].sort_values("time_sec")
        ejes = [np.round(np.interp(t, suyo["time_sec"], suyo[eje]) * 10).astype(int) for eje in ("field_x", "field_y")]
        gente.append({"n": n, "local": suyo["team"].iloc[0] == "home", "arquero": suyo["class_name"].iloc[0] == "goalkeeper",
                      **{k: np.diff(v, prepend=0).tolist() for k, v in zip("xy", ejes)}})   # decímetros, como diferencias
    veta = []
    for a in np.arange(0, duracion, PASO):
        cuadro = df[df["frame"] == df.loc[(df["time_sec"] - a).abs().idxmin(), "frame"]]
        veta.append([round(medir_bloque(jugadores_de_campo(cuadro[cuadro["team"] == e]))["profundidad"], 1) for e in ("home", "away")])
    tags = [{"t": s, "tipo": tipo, "local": e == "home"} for s, tipo, e in
            db.execute("SELECT time_sec, tag_type, team FROM events WHERE match_name = ? ORDER BY time_sec", (VIDEO,))]
    paradas = db.execute("SELECT inicio_sec, fin_sec FROM paradas WHERE match_name = ? ORDER BY 1", (VIDEO,)).fetchall()
    salida = RAIZ / "landing" / "src" / "datos.json"
    salida.write_text(json.dumps({"hz": HZ, "paso": PASO, "duracion": duracion, "gente": gente, "veta": veta, "tags": tags, "paradas": paradas},
                                 separators=(",", ":"), ensure_ascii=False, default=bool), encoding="utf-8")
    print(f"{salida.relative_to(RAIZ)}: {salida.stat().st_size // 1024} KB, {len(tags)} tags, {len(veta)} instantes")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
