import sqlite3

from components import tagging


def test_un_tag_guarda_su_clip_y_su_autor(base):
    tagging.save_event("partido", "Presión", 100.0, "home", "ana")
    tagging.save_event("partido", "Salida", 2.0, "away", "ana")
    tagging.save_event("otro", "Presión", 50.0, "home", "ana")
    ev = tagging.get_events("partido")
    assert ev[["inicio_sec", "fin_sec"]].to_numpy().tolist() == [[0, 12], [95, 110]]
    assert set(ev["created_by"]) == {"ana"}


def test_evento_anterior_a_los_clips(base):
    with sqlite3.connect(base) as conn:
        conn.execute("INSERT INTO events (match_name, tag_type, time_sec) VALUES ('partido', 'Presión', 50)")
    assert tagging.get_events("partido")[["inicio_sec", "fin_sec"]].iloc[0].tolist() == [50, 65]


def test_juego_detenido_abre_y_cierra(base):
    assert tagging.alternar_parada("partido", 60)[0] == "abierta"
    assert tagging.get_paradas("partido", solo_cerradas=True).empty
    assert tagging.alternar_parada("partido", 40)[0] == "cerrada"   # se retrocedió el video
    assert tagging.get_paradas("partido")[["inicio_sec", "fin_sec"]].iloc[0].tolist() == [40, 60]


def test_init_db_no_pisa_los_datos(base):
    tagging.save_event("partido", "Presión", 100.0, "home")
    tagging.init_db()
    assert len(tagging.get_events("partido")) == 1
