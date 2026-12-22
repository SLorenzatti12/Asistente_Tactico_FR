"""
Tags, tipos de evento y paradas ("Juego detenido") — SQLite local
==================================================================
Tablas `events`, `event_types` y `paradas`. Hasta el 22/12/2026 este código
estaba en frontend/app/components/tagging.py (Luci); se movió para que lo usen
por igual el dashboard y la API (backend/api/).

Editar y borrar dejan constancia en el registro de accesos
(registro_repo.py), con quién lo hizo.

La tabla vieja `semaforo` (una fila por dorsal) se sigue creando acá porque el
sync a la nube la lee (local.py); ya no se escribe.
"""

import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

from src.db import registro_repo

DB_PATH = Path(__file__).resolve().parents[3] / "data" / "db" / "analizador.sqlite"

EQUIPOS = {"home": "Local", "away": "Visitante"}

# Semilla de event_types la primera vez que se crea la tabla (ver init_db).
# Ya no es la lista "viva" de botones — eso ahora sale de la base.
_DEFAULT_TAG_TYPES = ["Presión", "Salida", "Transición", "Pelota parada"]

# Ventana de cada tag (12/11/2026): `time_sec` es el instante en que se apretó
# el botón, y el clip va de TAG_SEGUNDOS_ANTES antes a TAG_SEGUNDOS_DESPUES
# después (`inicio_sec`, `fin_sec`; piso en 0). La jugada empieza un poco antes
# de llegar a tocar el botón y sigue después. Hasta el 12/11 se guardaba un solo
# instante, 10 s antes de apretar: para esos eventos la ventana va de
# `time_sec` a `time_sec + 15` (ver get_events).
TAG_SEGUNDOS_ANTES = 5
TAG_SEGUNDOS_DESPUES = 10
_VENTANA_EVENTO_VIEJO = 15
JUEGO_DETENIDO = "Juego detenido"


def format_time(seconds: float) -> str:
    """Segundos crudos a mm:ss, para que el log se lea como un video y no como un timestamp."""
    seconds = int(seconds)
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def init_db() -> None:
    """
    Crea las tablas si no existen, y migra `events` agregando la columna
    `team` si la base ya existía de antes (creada sin esa columna).
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_name TEXT,
            tag_type TEXT,
            time_sec REAL,
            created_at TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS semaforo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_name TEXT,
            player_number INTEGER,
            rating TEXT,
            created_at TEXT
        )
    """)

    existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(events)").fetchall()}
    if "team" not in existing_cols:
        conn.execute("ALTER TABLE events ADD COLUMN team TEXT")

    # Quién tagueó / quién calificó: el nombre de usuario del login local.
    # Las filas de antes del login quedan en NULL ("sin dato").
    if "created_by" not in existing_cols:
        conn.execute("ALTER TABLE events ADD COLUMN created_by TEXT")
    # Ventana del clip de cada tag (12/11/2026); NULL en los eventos de antes.
    if "inicio_sec" not in existing_cols:
        conn.execute("ALTER TABLE events ADD COLUMN inicio_sec REAL")
        conn.execute("ALTER TABLE events ADD COLUMN fin_sec REAL")
    # Paradas tagueadas con el botón "Juego detenido": fin_sec en NULL mientras
    # el juego sigue detenido (se tocó una vez y todavía no la segunda).
    conn.execute(
        "CREATE TABLE IF NOT EXISTS paradas ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT, match_name TEXT NOT NULL,"
        " inicio_sec REAL NOT NULL, fin_sec REAL, created_by TEXT, created_at TEXT NOT NULL)"
    )
    semaforo_cols = {row[1] for row in conn.execute("PRAGMA table_info(semaforo)").fetchall()}
    if "created_by" not in semaforo_cols:
        conn.execute("ALTER TABLE semaforo ADD COLUMN created_by TEXT")

    # Chequeo ANTES del CREATE: si la tabla ya existía (aunque hoy esté
    # vacía porque alguien borró todos los tipos a propósito), no la
    # volvemos a sembrar — solo se siembra la primera vez que se crea.
    event_types_existed = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='event_types'"
    ).fetchone() is not None

    conn.execute("""
        CREATE TABLE IF NOT EXISTS event_types (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            scope TEXT NOT NULL CHECK(scope IN ('home', 'away', 'both'))
        )
    """)

    if not event_types_existed:
        conn.executemany(
            "INSERT INTO event_types (name, scope) VALUES (?, 'both')",
            [(name,) for name in _DEFAULT_TAG_TYPES],
        )

    # Migración aditiva para el orden manual (drag-and-drop) POR EQUIPO: dos
    # columnas en vez de una sola, porque un mismo tipo puede ir en distinta
    # posición para Local que para Visitante.
    event_type_cols = {row[1] for row in conn.execute("PRAGMA table_info(event_types)").fetchall()}
    if "sort_order_home" not in event_type_cols:
        conn.execute("ALTER TABLE event_types ADD COLUMN sort_order_home INTEGER")
        conn.execute("ALTER TABLE event_types ADD COLUMN sort_order_away INTEGER")
        if "sort_order" in event_type_cols:
            # Ya existía un único orden (de antes de separar por equipo) —
            # se usa como punto de partida para las dos listas nuevas, así
            # no se pierde el orden que ya se había armado a mano. Queda
            # como punto de partida común; a partir de acá pueden divergir.
            conn.execute("UPDATE event_types SET sort_order_home = sort_order, sort_order_away = sort_order")
        else:
            for i, (row_id,) in enumerate(conn.execute("SELECT id FROM event_types ORDER BY id").fetchall()):
                conn.execute(
                    "UPDATE event_types SET sort_order_home = ?, sort_order_away = ? WHERE id = ?",
                    (i, i, row_id),
                )

    # Emoji opcional por tipo, para el timeline (ver _render_events_timeline).
    if "emoji" not in event_type_cols:
        conn.execute("ALTER TABLE event_types ADD COLUMN emoji TEXT")

    conn.commit()
    conn.close()


def ventana_tag(t_pulsacion: float) -> tuple[float, float]:
    """(inicio, fin) del clip de un tag apretado en `t_pulsacion`."""
    return max(0.0, t_pulsacion - TAG_SEGUNDOS_ANTES), t_pulsacion + TAG_SEGUNDOS_DESPUES


def save_event(match_name: str, tag_type: str, t_pulsacion: float, team: str, usuario: str | None = None) -> int:
    """Guarda el tag con el instante en que se apretó el botón (`time_sec`) y
    su ventana (ver TAG_SEGUNDOS_ANTES). `usuario`: quién tagueó. Devuelve el id."""
    inicio, fin = ventana_tag(t_pulsacion)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute(
        "INSERT INTO events (match_name, tag_type, time_sec, inicio_sec, fin_sec, team, created_at, created_by) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (match_name, tag_type, t_pulsacion, inicio, fin, team, datetime.now().isoformat(), usuario),
    )
    conn.commit()
    conn.close()
    return cur.lastrowid


def _describir(tag_type: str, team: str, time_sec: float) -> str:
    """Texto para el registro de accesos: "Presión · Local · 00:20"."""
    return f"{tag_type} · {EQUIPOS.get(team, team)} · {format_time(time_sec)}"


def update_event(match_name: str, event: dict, tag_type: str, time_sec: float, team: str,
                 actor: dict | None) -> None:
    """Corregir el segundo de un tag mueve también su ventana. `event`: la
    fila de get_events() antes del cambio."""
    inicio, fin = ventana_tag(time_sec)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "UPDATE events SET tag_type = ?, time_sec = ?, inicio_sec = ?, fin_sec = ?, team = ? WHERE id = ?",
        (tag_type, time_sec, inicio, fin, team, int(event["id"])),
    )
    conn.commit()
    conn.close()
    registro_repo.registrar(
        "evento_editado", actor, objetivo=match_name,
        detalle=f"#{event['id']}: {_describir(event['tag_type'], event['team'], event['time_sec'])} → "
                f"{_describir(tag_type, team, time_sec)}")


# ── Juego detenido: un toque al parar, otro al reanudar ─────────
def parada_abierta(match_name: str) -> dict | None:
    """La parada que se empezó a taguear y todavía no se cerró, si hay."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    fila = conn.execute(
        "SELECT * FROM paradas WHERE match_name = ? AND fin_sec IS NULL ORDER BY id DESC LIMIT 1", (match_name,)
    ).fetchone()
    conn.close()
    return dict(fila) if fila else None


def alternar_parada(match_name: str, t: float, usuario: str | None = None) -> tuple[str, dict]:
    """Si no hay una parada abierta, la abre en `t`; si hay, la cierra en `t`.
    Devuelve ("abierta" | "cerrada", la parada). Si se cierra antes del
    comienzo (se retrocedió el video), quedan ordenados."""
    abierta = parada_abierta(match_name)
    conn = sqlite3.connect(DB_PATH)
    if abierta is None:
        cur = conn.execute(
            "INSERT INTO paradas (match_name, inicio_sec, created_by, created_at) VALUES (?, ?, ?, ?)",
            (match_name, float(t), usuario, datetime.now().isoformat()))
        resultado = ("abierta", {"id": cur.lastrowid, "inicio_sec": float(t), "fin_sec": None})
    else:
        inicio, fin = sorted((float(abierta["inicio_sec"]), float(t)))
        conn.execute("UPDATE paradas SET inicio_sec = ?, fin_sec = ? WHERE id = ?", (inicio, fin, abierta["id"]))
        resultado = ("cerrada", {"id": abierta["id"], "inicio_sec": inicio, "fin_sec": fin})
    conn.commit()
    conn.close()
    return resultado


def get_paradas(match_name: str, solo_cerradas: bool = False) -> pd.DataFrame:
    """Las paradas tagueadas del partido, en orden."""
    filtro = " AND fin_sec IS NOT NULL" if solo_cerradas else ""
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(
        f"SELECT id, inicio_sec, fin_sec, created_by FROM paradas WHERE match_name = ?{filtro} ORDER BY inicio_sec",
        conn, params=(match_name,))
    conn.close()
    return df


def delete_parada(match_name: str, parada: dict, actor: dict | None) -> None:
    """`parada`: la fila de get_paradas()."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM paradas WHERE id = ?", (int(parada["id"]),))
    conn.commit()
    conn.close()
    fin = "sigue detenido" if pd.isna(parada["fin_sec"]) else format_time(parada["fin_sec"])
    registro_repo.registrar(
        "evento_borrado", actor, objetivo=match_name,
        detalle=f"{JUEGO_DETENIDO} #{parada['id']}: {format_time(parada['inicio_sec'])}–{fin} "
                f"(tagueado por {parada.get('created_by') or 'sin dato'})")


def delete_event(match_name: str, event: dict, actor: dict | None) -> None:
    """`event`: la fila de get_events()."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM events WHERE id = ?", (int(event["id"]),))
    conn.commit()
    conn.close()
    registro_repo.registrar(
        "evento_borrado", actor, objetivo=match_name,
        detalle=f"#{event['id']}: {_describir(event['tag_type'], event['team'], event['time_sec'])} "
                f"(tagueado por {event.get('created_by') or 'sin dato'})")


# ── Tipos de evento (botones configurables) ─────────────────────
_SORT_COL = {"home": "sort_order_home", "away": "sort_order_away"}


def get_all_event_types() -> list[dict]:
    """Todos los tipos de evento (cualquier equipo), por orden de creación — usado
    para el dropdown de "re-tipear" un evento histórico en _edit_event_dialog,
    donde el orden por equipo no aplica."""
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT id, name, scope, emoji FROM event_types ORDER BY id").fetchall()
    conn.close()
    return [{"id": r[0], "name": r[1], "scope": r[2], "emoji": r[3] or ""} for r in rows]


def get_event_types_for_team(team: str) -> list[dict]:
    """Tipos visibles para tagear con este equipo activo (scope propio o 'both'),
    en el orden manual PROPIO de ese equipo (sort_order_home / sort_order_away)."""
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        f"SELECT id, name, scope, emoji FROM event_types WHERE scope = ? OR scope = 'both' ORDER BY {_SORT_COL[team]}",
        (team,),
    ).fetchall()
    conn.close()
    return [{"id": r[0], "name": r[1], "scope": r[2], "emoji": r[3] or ""} for r in rows]


def reorder_event_types(team: str, ordered_names: list[str]) -> None:
    """Aplica el nuevo orden (de streamlit_sortables, que trabaja con nombres) SOLO
    a la columna de orden de `team` — el orden del otro equipo no se toca."""
    conn = sqlite3.connect(DB_PATH)
    col = _SORT_COL[team]
    for i, name in enumerate(ordered_names):
        conn.execute(f"UPDATE event_types SET {col} = ? WHERE name = ?", (i, name))
    conn.commit()
    conn.close()


def create_event_type(name: str, scope: str, emoji: str = "") -> tuple[bool, str]:
    """(ok, mensaje). Falla si el nombre está vacío o ya existe (UNIQUE). Se agrega
    al final del orden de cada equipo al que aplique según `scope`. `emoji` es opcional."""
    name = name.strip()
    if not name:
        return False, "El nombre no puede estar vacío."
    conn = sqlite3.connect(DB_PATH)
    try:
        order_home = order_away = None
        if scope in ("home", "both"):
            order_home = conn.execute("SELECT COALESCE(MAX(sort_order_home), -1) + 1 FROM event_types").fetchone()[0]
        if scope in ("away", "both"):
            order_away = conn.execute("SELECT COALESCE(MAX(sort_order_away), -1) + 1 FROM event_types").fetchone()[0]
        conn.execute(
            "INSERT INTO event_types (name, scope, sort_order_home, sort_order_away, emoji) VALUES (?, ?, ?, ?, ?)",
            (name, scope, order_home, order_away, emoji.strip() or None),
        )
        conn.commit()
        return True, f'Tipo "{name}" creado.'
    except sqlite3.IntegrityError:
        return False, f'Ya existe un tipo de evento llamado "{name}".'
    finally:
        conn.close()


def update_event_type(type_id: int, name: str, scope: str, emoji: str = "") -> tuple[bool, str]:
    """
    (ok, mensaje). No toca `events` — los eventos ya tagueados conservan el nombre viejo.
    Si el nuevo scope agrega un equipo que este tipo no tenía antes (ej. pasa de
    "Solo Local" a "Ambos"), le asigna un sort_order al final de la lista de ese
    equipo — si no, quedaría sin orden y no aparecería en el drag-and-drop.
    """
    name = name.strip()
    if not name:
        return False, "El nombre no puede estar vacío."
    conn = sqlite3.connect(DB_PATH)
    try:
        for team, col in _SORT_COL.items():
            if scope in (team, "both"):
                current = conn.execute(f"SELECT {col} FROM event_types WHERE id = ?", (type_id,)).fetchone()[0]
                if current is None:
                    next_order = conn.execute(f"SELECT COALESCE(MAX({col}), -1) + 1 FROM event_types").fetchone()[0]
                    conn.execute(f"UPDATE event_types SET {col} = ? WHERE id = ?", (next_order, type_id))
        conn.execute(
            "UPDATE event_types SET name = ?, scope = ?, emoji = ? WHERE id = ?",
            (name, scope, emoji.strip() or None, type_id),
        )
        conn.commit()
        return True, f'Tipo actualizado a "{name}".'
    except sqlite3.IntegrityError:
        return False, f'Ya existe un tipo de evento llamado "{name}".'
    finally:
        conn.close()


def delete_event_type(type_id: int) -> None:
    """Borra el tipo de la lista de botones. No toca `events`: el historial queda intacto."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM event_types WHERE id = ?", (type_id,))
    conn.commit()
    conn.close()


def get_events(match_name: str) -> pd.DataFrame:
    """
    Todos los eventos tagueados de este partido (id incluido), orden cronológico,
    con la ventana de cada uno (`inicio_sec`, `fin_sec`; para los de antes del
    12/11/2026, de `time_sec` a `time_sec + 15`).
    El emoji sale de un LEFT JOIN por nombre contra event_types — es un lookup
    "mejor esfuerzo" (no una FK real, ver decisión de diseño de tag_type como
    texto libre): si el tipo fue renombrado o borrado, el evento viejo queda
    sin emoji en vez de romper o mostrar uno incorrecto.
    """
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(
        """
        SELECT e.id, e.team, e.tag_type, e.time_sec,
               COALESCE(e.inicio_sec, e.time_sec) AS inicio_sec,
               COALESCE(e.fin_sec, e.time_sec + ?) AS fin_sec,
               e.created_by, et.emoji
        FROM events e
        LEFT JOIN event_types et ON et.name = e.tag_type
        WHERE e.match_name = ?
        ORDER BY e.time_sec ASC
        """,
        conn,
        params=(_VENTANA_EVENTO_VIEJO, match_name),
    )
    conn.close()
    return df
