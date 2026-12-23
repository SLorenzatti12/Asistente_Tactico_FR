"""Informe del partido: qué se mide, qué se deja afuera y qué llega por la API."""
import pandas as pd

from src import partidos
from src.analysis.informe import MAPA_COLUMNAS, VENTANA_SEG, medir_tiempo
from src.db import eventos_repo, partido_repo, revision_patrones_repo
from test_api import _ingresar, cliente  # noqa: F401 — el fixture
from test_api_analisis import _partido, partido  # noqa: F401 — el fixture


def _quieto(segundos=300, jugadores=10, estirar=()) -> pd.DataFrame:
    """Dos equipos parados: 30 m de punta a punta y 40 a lo ancho. En `estirar` (desde, hasta), el local mide 45."""
    filas = []
    for t in range(segundos):
        largo = 45 if any(a <= t < b for a, b in estirar) else 30
        for equipo, desde in (("home", 10), ("away", 60)):
            mide = largo if equipo == "home" else 30
            for k in range(jugadores):
                filas.append({"frame": t * 25, "time_sec": float(t), "track_id": k + (0 if equipo == "home" else 100),
                              "class_name": "player", "team": equipo, "field_x": desde + mide * k / (jugadores - 1),
                              "field_y": 10 + 40 * (k % 3) / 2})
    return pd.DataFrame(filas)


NUNCA = ((0.0, 0.5),)   # una parada tagueada que no saca nada: con todos quietos, la estimación diría "detenido" siempre


def test_bloque_tipico_y_donde_se_estira():
    r = medir_tiempo(_quieto(estirar=((100, 130),)), ((200.0, 230.0),))
    local = r["bloque"][0]
    assert (local["profundidad"], local["amplitud"], local["medido"]) == (30, 40, 1)
    assert r["detenido"] == {"fuente": "tagueado", "tramos": [(200, 230)]}
    mayor = next(e for e in r["estirado"] if e["equipo"] == "home")
    assert mayor["profundidad"] == 45 and 100 - VENTANA_SEG < mayor["inicio"] < 130
    assert len(r["estirado"]) == 2   # uno por equipo


def test_con_pocos_a_la_vista_no_se_informa_el_bloque():
    r = medir_tiempo(_quieto(jugadores=7), NUNCA)
    assert all(b["profundidad"] is None and b["medido"] == 0 for b in r["bloque"]) and r["estirado"] == []


def test_minuto_a_minuto_con_el_local_siempre_hacia_la_derecha():
    df = _quieto()
    r = medir_tiempo(df, ((60.0, 115.0),))
    assert r["local_ataca"] == 1 and len(r["minutos"]) == 5
    assert r["minutos"][0]["home"] == {"centro": [25, 28], "caja": [10, 40, 10, 50]} and r["minutos"][0]["away"]["centro"][0] == 75
    assert r["minutos"][1] == {"home": None, "away": None}   # detenido casi todo el minuto
    # En el otro tiempo juegan al revés, y el informe los muestra igual.
    otro = medir_tiempo(df.assign(field_x=105 - df["field_x"], field_y=68 - df["field_y"]), ((60.0, 115.0),))
    assert otro["local_ataca"] == -1 and otro["minutos"] == r["minutos"] and otro["mapa"] == r["mapa"]


def test_el_centro_se_informa_con_menos_jugadores_que_el_largo():
    r = medir_tiempo(_quieto(jugadores=6), NUNCA)
    assert r["minutos"][0]["home"]["centro"] == [25, 30] and r["minutos"][0]["home"]["caja"] is None
    assert medir_tiempo(_quieto(jugadores=5), NUNCA)["minutos"][0] == {"home": None, "away": None}


def test_por_donde_anduvo():
    local, visitante = medir_tiempo(_quieto(), NUNCA)["mapa"]
    assert local["en_campo_rival"] == 0 and visitante["en_campo_rival"] == 0   # cada uno en su mitad
    ocupadas = [i % MAPA_COLUMNAS for i, v in enumerate(local["celdas"]) if v > 0]
    assert max(local["celdas"]) == 1 and max(ocupadas) < MAPA_COLUMNAS / 2


def test_un_arquero_que_figura_como_jugador_no_estira_el_bloque():
    df = _quieto(jugadores=9)
    arquero = df[df["track_id"] == 0].assign(track_id=50, field_x=0.0)
    df = pd.concat([df, arquero], ignore_index=True)
    df.attrs["equipos_info"] = {"ids_arquero": [50]}
    assert medir_tiempo(df, NUNCA)["bloque"][0]["profundidad"] == 30


def test_el_juego_detenido_no_cuenta_para_el_bloque():
    r = medir_tiempo(_quieto(estirar=((100, 130),)), ((95.0, 135.0),))
    assert max(e["profundidad"] for e in r["estirado"]) == 30


def test_sin_equipos_igual_hay_informe():
    r = medir_tiempo(_quieto().drop(columns="team"))
    assert r["bloque"] == r["minutos"] == r["mapa"] == [] and r["local_ataca"] is None
    assert r["detenido"]["fuente"] == "estimado" and r["duracion"] == 299


def test_api_junta_los_dos_tiempos(partido):  # noqa: F811
    df = _partido()
    espejo = df.assign(field_x=102 - df["field_x"])
    espejo.attrs = df.attrs
    df.to_parquet(partidos.OUTPUTS / "uno_coords_field.parquet")
    espejo.to_parquet(partidos.OUTPUTS / "dos_coords_field.parquet")
    partido_repo.init_partidos_table()
    for nombre, tiempo in (("uno", 1), ("dos", 2)):
        partido_repo.set_tiempo(nombre, "Uno vs Otro", tiempo)
    for t, equipo in ((20, "home"), (40, "home"), (60, "away")):
        eventos_repo.save_event("uno", "Salida", t, equipo)
    guardar = lambda n, v, c: revision_patrones_repo.guardar(  # noqa: E731
        "uno", {"patron": "desconectado", "track_id": n, "team": "home", "evidencia_seg": [(10.0 * n, 10.0 * n + 5)], "valor_tecnico": 1.0,
                "severidad": 1.0}, v, c, {}, "coach")
    guardar(4, "util", "se abre")
    guardar(5, "correcto", "está bien ahí")
    guardar(6, "no_se_ve", None)
    revision_patrones_repo.guardar_tramo("uno", "desconectado", 5, 33.0, 36.0, "util", {}, "coach")
    _ingresar(partido, "viewer")
    r = partido.get("/api/partidos/dos/informe")
    assert r.status_code == 200
    uno, dos = r.json()
    assert [(t["match_name"], t["tiempo"], t["aviso"]) for t in (uno, dos)] == [("uno", 1, None), ("dos", 2, None)]
    assert [(t["tipo"], t["equipo"], t["t"]) for t in uno["tags"]] == [("Salida", "home", 20), ("Salida", "home", 40), ("Salida", "away", 60)]
    assert [(u["numero"], u["inicios"], u["comentario"]) for u in uno["utiles"]] == [(5, [33.0], None), (4, [40.0], "se abre")]
    assert dos["tags"] == dos["utiles"] == [] and (uno["local_ataca"], dos["local_ataca"]) == (1, -1)
    # La jugada son los segundos que siguen, con todos los que estaban.
    jugada = uno["utiles"][0]["jugada"]
    assert (jugada["tiempos"][0], jugada["tiempos"][-1]) == (33, 33 + VENTANA_SEG) and set(jugada["track"]) == {*range(1, 11), *range(101, 111)}
    assert len(partido.get("/api/partidos/suelto/informe").json()) == 1


def test_api_partido_inexistente(partido):  # noqa: F811
    _ingresar(partido, "viewer")
    assert partido.get("/api/partidos/no_existe/informe").status_code == 404
