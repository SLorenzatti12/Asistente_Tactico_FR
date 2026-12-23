"""
Usuarios locales, contraseñas y permisos por rol
==================================================
El login del dashboard es LOCAL: usuarios y contraseñas viven en la misma
SQLite de la laptop (data/db/analizador.sqlite) y funciona sin internet,
como todo lo que pasa en la cancha. El login de Streamlit (`st.login`) no
sirve acá: usa un proveedor externo (Google, etc.) por internet.

Las contraseñas no se guardan: se guarda un hash scrypt (biblioteca estándar,
`hashlib.scrypt`) con sal aleatoria por usuario. Este control es de la
pantalla: quien tenga acceso a los archivos de la laptop puede leer la base
o los parquets directamente. Los usuarios y sus hashes NO se sincronizan a
Supabase (allá, si se agrega login, va Supabase Auth — ver
docs/context/8-base-de-datos-hibrida.md).

Roles: los mismos cuatro del esquema de la nube (backend/db/schema_cloud.sql).
El primer admin se crea por consola (backend/scripts/usuarios.py); después el admin
administra el resto desde la vista "Usuarios" del dashboard.

Cada ingreso (correcto o no) y cada cambio queda en el registro
(registro_repo), con quién lo hizo: `actor` es el usuario de la sesión, o
None si viene de la consola. Después de MAX_INTENTOS_FALLIDOS ingresos
fallidos seguidos con el mismo nombre de usuario y desde el mismo lugar
(o MAX_INTENTOS_EN_TOTAL desde cualquiera), ese nombre queda bloqueado hasta que el más viejo salga de la ventana de
VENTANA_BLOQUEO_MIN minutos (un ingreso correcto o una contraseña nueva
puesta por el admin reinician la cuenta).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from src.db import registro_repo

DB_PATH = Path(__file__).resolve().parents[3] / "data" / "db" / "analizador.sqlite"

ROLES = {
    "admin": "Administrador",
    "analyst": "Analista",
    "coach": "Cuerpo técnico",
    "viewer": "Solo lectura",
}

# Qué puede hacer cada rol. Ver el dashboard (Mesa táctica, Jugadores,
# Patrones) lo puede cualquier usuario activo.
PERMISOS = {
    "admin":   {"taguear", "gestionar_partido", "gestionar_plantel", "calificar_semaforo",
                "ver_semaforo", "administrar_usuarios", "revisar_patrones"},
    "analyst": {"taguear", "gestionar_partido", "gestionar_plantel", "ver_semaforo", "revisar_patrones"},
    "coach":   {"calificar_semaforo", "ver_semaforo", "revisar_patrones"},
    "viewer":  {"ver_semaforo"},
}

# Función en el cuerpo técnico (27/10/2026): cada una tiene su columna de
# valoración en el semáforo, y solo la completa quien tiene esa función.
# Es independiente del rol (un admin que además es el DT tiene función "dt").
FUNCIONES = {
    "dt": "DT",
    "ayudante": "Ayudante de campo",
    "coordinador": "Coordinador",
}

MIN_LARGO_CONTRASENA = 8
MAX_INTENTOS_FALLIDOS = 5
# En internet, contar solo por nombre dejaría que un desconocido bloquee al DT con 5
# intentos. Se cuenta por dirección de red, y este tope frena a quien use muchas:
# a lo sumo 200 claves por hora para un usuario.
MAX_INTENTOS_EN_TOTAL = 50
VENTANA_BLOQUEO_MIN = 15
INACTIVIDAD_MAX_MIN = 30   # la sesión se cierra sola


class IngresoBloqueado(Exception):
    """Demasiados ingresos fallidos seguidos con ese nombre de usuario."""

    def __init__(self, minutos: int):
        super().__init__(f"Demasiados intentos fallidos. Probá de nuevo en {minutos} min.")
        self.minutos = minutos

# scrypt: N=2^14, r=8, p=1 (~16 MB, decenas de ms por intento en una laptop).
_SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1, "dklen": 32}


def puede(rol: str | None, permiso: str) -> bool:
    return permiso in PERMISOS.get(rol or "", set())


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_usuarios_table() -> None:
    conn = _connect()
    try:
        conn.execute(f"""
            CREATE TABLE IF NOT EXISTS usuarios (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario         TEXT NOT NULL UNIQUE COLLATE NOCASE,
                nombre          TEXT NOT NULL,
                rol             TEXT NOT NULL CHECK (rol IN ({", ".join(repr(r) for r in ROLES)})),
                hash_contrasena TEXT NOT NULL,
                activo          INTEGER NOT NULL DEFAULT 1,
                created_at      TEXT NOT NULL,
                ultimo_ingreso  TEXT
            )
        """)
        cols = {r[1] for r in conn.execute("PRAGMA table_info(usuarios)").fetchall()}
        if "funcion" not in cols:
            conn.execute("ALTER TABLE usuarios ADD COLUMN funcion TEXT")
        conn.commit()
    finally:
        conn.close()


# ── Contraseñas ─────────────────────────────────────────────
def _hashear(contrasena: str, sal: bytes | None = None) -> str:
    sal = sal or os.urandom(16)
    h = hashlib.scrypt(contrasena.encode("utf-8"), salt=sal, **_SCRYPT)
    return "scrypt${n}${r}${p}${sal}${h}".format(
        n=_SCRYPT["n"], r=_SCRYPT["r"], p=_SCRYPT["p"],
        sal=base64.b64encode(sal).decode(), h=base64.b64encode(h).decode())


def _coincide(contrasena: str, guardado: str) -> bool:
    try:
        _, n, r, p, sal, h = guardado.split("$")
        calculado = hashlib.scrypt(contrasena.encode("utf-8"), salt=base64.b64decode(sal),
                                   n=int(n), r=int(r), p=int(p), dklen=len(base64.b64decode(h)))
        return hmac.compare_digest(calculado, base64.b64decode(h))
    except (ValueError, TypeError):
        return False


def validar_contrasena(contrasena: str) -> str | None:
    """Mensaje de error si la contraseña no sirve, o None si está bien."""
    if len(contrasena) < MIN_LARGO_CONTRASENA:
        return f"La contraseña tiene que tener al menos {MIN_LARGO_CONTRASENA} caracteres."
    return None


# ── Usuarios ────────────────────────────────────────────────
def _publico(row: sqlite3.Row | None) -> dict | None:
    """Datos del usuario sin el hash de la contraseña."""
    if row is None:
        return None
    d = dict(row)
    d.pop("hash_contrasena", None)
    d["activo"] = bool(d["activo"])
    return d


def crear_usuario(usuario: str, nombre: str, rol: str, contrasena: str, actor: dict | None = None,
                  funcion: str | None = None) -> dict:
    usuario = usuario.strip()
    if not usuario or not nombre.strip():
        raise ValueError("Usuario y nombre son obligatorios.")
    if rol not in ROLES:
        raise ValueError(f"Rol desconocido: {rol}")
    if funcion is not None and funcion not in FUNCIONES:
        raise ValueError(f"Función desconocida: {funcion}")
    error = validar_contrasena(contrasena)
    if error:
        raise ValueError(error)
    conn = _connect()
    try:
        try:
            conn.execute(
                "INSERT INTO usuarios (usuario, nombre, rol, hash_contrasena, created_at, funcion) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (usuario, nombre.strip(), rol, _hashear(contrasena), datetime.now().isoformat(timespec="seconds"),
                 funcion))
        except sqlite3.IntegrityError:
            raise ValueError(f"Ya existe el usuario '{usuario}'.") from None
        conn.commit()
        creado = _publico(conn.execute("SELECT * FROM usuarios WHERE usuario = ?", (usuario,)).fetchone())
    finally:
        conn.close()
    registro_repo.registrar("usuario_creado", actor, objetivo=creado["usuario"],
                            detalle=f"rol: {rol}" + (f" · función: {funcion}" if funcion else ""))
    return creado


def minutos_de_bloqueo(usuario: str, origen: str | None = None) -> int:
    """0 si ese nombre de usuario puede intentar ingresar desde `origen`; si
    no, los minutos que faltan (redondeados para arriba) para que se desbloquee."""
    fallidos = registro_repo.fallidos_recientes(usuario.strip(), VENTANA_BLOQUEO_MIN)
    minutos = 0
    for fechas, tope in (([f for f, o in fallidos if o == origen], MAX_INTENTOS_FALLIDOS),
                         ([f for f, _ in fallidos], MAX_INTENTOS_EN_TOTAL)):
        if len(fechas) >= tope:
            # Se desbloquea cuando el más viejo de los últimos N sale de la ventana.
            falta = datetime.fromisoformat(fechas[-tope]) + timedelta(minutes=VENTANA_BLOQUEO_MIN) - datetime.now()
            minutos = max(minutos, 1, -(-int(falta.total_seconds()) // 60))
    return minutos


def verificar(usuario: str, contrasena: str, origen: str | None = None) -> dict | None:
    """El usuario si la contraseña es correcta y está activo; None si no.
    Registra el intento, con la dirección de red desde la que llegó si la
    hay (`origen`; el dashboard de la laptop no la tiene). Lanza IngresoBloqueado si ese nombre de usuario
    tiene demasiados intentos fallidos recientes (sin mirar la contraseña)."""
    usuario = usuario.strip()
    minutos = minutos_de_bloqueo(usuario, origen)
    if minutos:
        registro_repo.registrar("ingreso_bloqueado", None, objetivo=usuario, origen=origen)
        raise IngresoBloqueado(minutos)
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM usuarios WHERE usuario = ?", (usuario,)).fetchone()
        if row is None:
            _coincide(contrasena, _hashear("relleno"))   # mismo costo que un usuario real
            ok = False
        else:
            ok = _coincide(contrasena, row["hash_contrasena"]) and bool(row["activo"])
        if not ok:
            registro_repo.registrar("ingreso_fallido", None, objetivo=usuario, origen=origen)
            return None
        conn.execute("UPDATE usuarios SET ultimo_ingreso = ? WHERE id = ?",
                     (datetime.now().isoformat(timespec="seconds"), row["id"]))
        conn.commit()
        u = _publico(conn.execute("SELECT * FROM usuarios WHERE id = ?", (row["id"],)).fetchone())
    finally:
        conn.close()
    registro_repo.registrar("ingreso", u, objetivo=u["usuario"], origen=origen)
    return u


def comprobar_contrasena(usuario_id: int, contrasena: str) -> bool:
    """¿Es la contraseña de este usuario? Para pedir la actual antes de
    cambiarla: no cuenta como ingreso ni actualiza el último ingreso."""
    conn = _connect()
    try:
        row = conn.execute("SELECT usuario, hash_contrasena FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return False
    if _coincide(contrasena, row["hash_contrasena"]):
        return True
    registro_repo.registrar("contrasena_actual_incorrecta", {"id": usuario_id, "usuario": row["usuario"]},
                            objetivo=row["usuario"])
    return False


def obtener(usuario_id: int) -> dict | None:
    conn = _connect()
    try:
        return _publico(conn.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone())
    finally:
        conn.close()


def listar() -> list[dict]:
    conn = _connect()
    try:
        return [_publico(r) for r in conn.execute("SELECT * FROM usuarios ORDER BY activo DESC, nombre").fetchall()]
    finally:
        conn.close()


def hay_usuarios() -> bool:
    conn = _connect()
    try:
        return conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] > 0
    finally:
        conn.close()


def _admins_activos(conn: sqlite3.Connection, salvo: int | None = None) -> int:
    return conn.execute("SELECT COUNT(*) FROM usuarios WHERE rol = 'admin' AND activo = 1 AND id != ?",
                        (salvo if salvo is not None else -1,)).fetchone()[0]


def _nombre(conn: sqlite3.Connection, usuario_id: int) -> str | None:
    row = conn.execute("SELECT usuario FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
    return row["usuario"] if row else None


def cambiar_rol(usuario_id: int, rol: str, actor: dict | None = None) -> None:
    if rol not in ROLES:
        raise ValueError(f"Rol desconocido: {rol}")
    conn = _connect()
    try:
        actual = conn.execute("SELECT rol, activo FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
        if actual and actual["rol"] == "admin" and rol != "admin" and actual["activo"] \
                and _admins_activos(conn, salvo=usuario_id) == 0:
            raise ValueError("Tiene que quedar al menos un administrador activo.")
        conn.execute("UPDATE usuarios SET rol = ? WHERE id = ?", (rol, usuario_id))
        conn.commit()
        nombre = _nombre(conn, usuario_id)
    finally:
        conn.close()
    if actual and actual["rol"] != rol:
        registro_repo.registrar("rol_cambiado", actor, objetivo=nombre, detalle=f"rol: {actual['rol']} → {rol}")


def cambiar_funcion(usuario_id: int, funcion: str | None, actor: dict | None = None) -> None:
    """Función en el cuerpo técnico (FUNCIONES), o None para sacarla."""
    if funcion is not None and funcion not in FUNCIONES:
        raise ValueError(f"Función desconocida: {funcion}")
    conn = _connect()
    try:
        antes = conn.execute("SELECT funcion FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
        conn.execute("UPDATE usuarios SET funcion = ? WHERE id = ?", (funcion, usuario_id))
        conn.commit()
        nombre = _nombre(conn, usuario_id)
    finally:
        conn.close()
    if antes and antes["funcion"] != funcion:
        registro_repo.registrar("funcion_cambiada", actor, objetivo=nombre,
                                detalle=f"función: {antes['funcion'] or 'ninguna'} → {funcion or 'ninguna'}")


def cambiar_activo(usuario_id: int, activo: bool, actor: dict | None = None) -> None:
    conn = _connect()
    try:
        actual = conn.execute("SELECT rol, activo FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
        if actual and not activo and actual["rol"] == "admin" and actual["activo"] \
                and _admins_activos(conn, salvo=usuario_id) == 0:
            raise ValueError("Tiene que quedar al menos un administrador activo.")
        conn.execute("UPDATE usuarios SET activo = ? WHERE id = ?", (int(activo), usuario_id))
        conn.commit()
        nombre = _nombre(conn, usuario_id)
    finally:
        conn.close()
    if actual and bool(actual["activo"]) != activo:
        registro_repo.registrar("usuario_activado" if activo else "usuario_desactivado", actor, objetivo=nombre)


def cambiar_contrasena(usuario_id: int, contrasena: str, actor: dict | None = None) -> None:
    """Pone una contraseña nueva. Si la pone otro (el admin o la consola),
    además desbloquea el ingreso de ese usuario."""
    error = validar_contrasena(contrasena)
    if error:
        raise ValueError(error)
    conn = _connect()
    try:
        conn.execute("UPDATE usuarios SET hash_contrasena = ? WHERE id = ?", (_hashear(contrasena), usuario_id))
        conn.commit()
        nombre = _nombre(conn, usuario_id)
    finally:
        conn.close()
    propia = actor is not None and actor.get("id") == usuario_id
    registro_repo.registrar("contrasena_cambiada", actor, objetivo=nombre,
                            detalle="la propia" if propia else "puesta por otro usuario o por consola")


def obtener_por_usuario(usuario: str) -> dict | None:
    conn = _connect()
    try:
        return _publico(conn.execute("SELECT * FROM usuarios WHERE usuario = ?", (usuario.strip(),)).fetchone())
    finally:
        conn.close()
