import sqlite3

from src.db import eventos_repo, registro_repo


def test_un_tag_guarda_su_clip_y_su_autor(base):
    eventos_repo.save_event("partido", "Presión", 100.0, "home", "ana")
    eventos_repo.save_event("partido", "Salida", 2.0, "away", "ana")
    eventos_repo.save_event("otro", "Presión", 50.0, "home", "ana")
    ev = eventos_repo.get_events("partido")
    assert ev[["inicio_sec", "fin_sec"]].to_numpy().tolist() == [[0, 12], [95, 110]]
    assert set(ev["created_by"]) == {"ana"}


def test_evento_anterior_a_los_clips(base):
    with sqlite3.connect(base) as conn:
        conn.execute("INSERT INTO events (match_name, tag_type, time_sec) VALUES ('partido', 'Presión', 50)")
    assert eventos_repo.get_events("partido")[["inicio_sec", "fin_sec"]].iloc[0].tolist() == [50, 65]


def test_juego_detenido_abre_y_cierra(base):
    assert eventos_repo.alternar_parada("partido", 60)[0] == "abierta"
    assert eventos_repo.get_paradas("partido", solo_cerradas=True).empty
    assert eventos_repo.alternar_parada("partido", 40)[0] == "cerrada"   # se retrocedió el video
    assert eventos_repo.get_paradas("partido")[["inicio_sec", "fin_sec"]].iloc[0].tolist() == [40, 60]


def test_init_db_no_pisa_los_datos(base):
    eventos_repo.save_event("partido", "Presión", 100.0, "home")
    eventos_repo.init_db()
    assert len(eventos_repo.get_events("partido")) == 1


def test_corregir_y_borrar_quedan_en_el_registro(base):
    ana = {"id": 1, "usuario": "ana"}
    eventos_repo.save_event("partido", "Presión", 100.0, "home", "beto")
    evento = eventos_repo.get_events("partido").iloc[0].to_dict()
    eventos_repo.update_event("partido", evento, "Salida", 30.0, "away", ana)
    corregido = eventos_repo.get_events("partido").iloc[0].to_dict()
    assert (corregido["tag_type"], corregido["inicio_sec"], corregido["fin_sec"]) == ("Salida", 25, 40)
    eventos_repo.delete_event("partido", corregido, ana)
    eventos_repo.alternar_parada("partido", 60)
    eventos_repo.delete_parada("partido", eventos_repo.get_paradas("partido").iloc[0].to_dict(), ana)
    assert eventos_repo.get_events("partido").empty and eventos_repo.get_paradas("partido").empty
    assert [(f["actor"], f["objetivo"], f["detalle"]) for f in registro_repo.listar()] == [
        ("ana", "partido", "Juego detenido #1: 01:00–sigue detenido (tagueado por sin dato)"),
        ("ana", "partido", "#1: Salida · Visitante · 00:30 (tagueado por beto)"),
        ("ana", "partido", "#1: Presión · Local · 01:40 → Salida · Visitante · 00:30"),
    ]
