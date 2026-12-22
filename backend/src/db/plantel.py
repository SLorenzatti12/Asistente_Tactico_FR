"""
Cambios del plantel: altas, correcciones, bajas e importación desde un CSV
==========================================================================
Compara, valida y guarda sobre roster_repo.py, y deja cada cambio en el
registro. Lo usan el dashboard y la API.
"""
import csv
import io

import pandas as pd

from src.db import registro_repo
from src.db import roster_repo as repo


def _dorsal(valor) -> int | None:
    if valor is None or pd.isna(valor) or str(valor).strip() == "":
        return None
    try:
        numero = int(float(valor))
    except (ValueError, OverflowError):
        raise ValueError(f"El dorsal «{valor}» no es un número.") from None
    if not 0 <= numero <= 99:
        raise ValueError(f"Dorsal fuera de rango: {numero} (va de 0 a 99).")
    return numero


def _texto(valor) -> str:
    return "" if valor is None or pd.isna(valor) else str(valor).strip()


def cambios_plantel(originales: list[dict], editado: pd.DataFrame) -> dict:
    """Compara el plantel guardado con la planilla editada.

    `originales`: filas de roster_repo.list_players_raw. `editado`: el
    DataFrame del editor, con columnas id, Apellido, Nombre, Dorsal (id
    vacío en las filas nuevas). Devuelve {"altas", "ediciones", "bajas",
    "errores"}; las filas nuevas sin nada escrito se ignoran.
    """
    por_id = {p["id"]: p for p in originales}
    altas, ediciones, errores = [], [], []
    vistos = set()
    for i, fila in editado.reset_index(drop=True).iterrows():
        apellido, nombre = _texto(fila.get("Apellido")), _texto(fila.get("Nombre"))
        pid = fila.get("id")
        pid = None if pid is None or pd.isna(pid) else int(pid)
        if pid is None and not apellido and not nombre and _texto(fila.get("Dorsal")) == "":
            continue   # fila nueva vacía
        try:
            dorsal = _dorsal(fila.get("Dorsal"))
        except (ValueError, TypeError) as e:
            errores.append(f"Fila {i + 1}: {e}")
            continue
        if not apellido:
            errores.append(f"Fila {i + 1}: falta el apellido.")
            continue
        if pid is None:
            altas.append({"apellido": apellido, "nombre": nombre, "dorsal": dorsal})
            continue
        vistos.add(pid)
        antes = por_id.get(pid)
        if antes and (antes.get("apellido") or "", antes.get("nombre") or "", antes.get("jersey_number")) != \
                (apellido, nombre, dorsal):
            ediciones.append({"id": pid, "apellido": apellido, "nombre": nombre, "dorsal": dorsal, "antes": antes})
    bajas = [p for pid, p in por_id.items() if pid not in vistos]
    return {"altas": altas, "ediciones": ediciones, "bajas": bajas, "errores": errores}


def aplicar(team_id: int, cambios: dict, yo: dict | None) -> None:
    """Guarda los cambios de cambios_plantel() y los anota en el registro, a
    nombre de `yo`: son datos personales de los jugadores."""
    for a in cambios["altas"]:
        repo.add_player(team_id, a["apellido"], a["nombre"], a["dorsal"])
        registro_repo.registrar("plantel_alta", yo, objetivo=repo.nombre_completo(a["nombre"], a["apellido"]),
                                detalle=f"dorsal {a['dorsal'] if a['dorsal'] is not None else '-'} · equipo {team_id}")
    for e in cambios["ediciones"]:
        repo.update_player(e["id"], e["apellido"], e["nombre"], e["dorsal"])
        antes = e["antes"]
        registro_repo.registrar(
            "plantel_edicion", yo, objetivo=repo.nombre_completo(e["nombre"], e["apellido"]),
            detalle=f"{antes['full_name']} #{antes['jersey_number'] if antes['jersey_number'] is not None else '-'} → "
                    f"{repo.nombre_completo(e['nombre'], e['apellido'])} "
                    f"#{e['dorsal'] if e['dorsal'] is not None else '-'} · equipo {team_id}")
    for b in cambios["bajas"]:
        repo.remove_player(b["id"])
        registro_repo.registrar("plantel_baja", yo, objetivo=b["full_name"],
                                detalle=f"dorsal {b['jersey_number'] if b['jersey_number'] is not None else '-'} "
                                        f"· equipo {team_id}")


def leer_csv(contenido: bytes) -> pd.DataFrame:
    """Plantilla del club desde un CSV (separado por coma o punto y coma),
    con columnas apellido y nombre, y opcionalmente dorsal (en cualquier
    orden, sin importar mayúsculas ni tildes en el encabezado)."""
    try:
        df = pd.read_csv(io.BytesIO(contenido), sep=None, engine="python", dtype=str)
    except (csv.Error, pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as e:
        raise ValueError("El archivo no se pudo leer como CSV separado por coma o punto y coma.") from e
    normal = {c: c.strip().lower().replace("ú", "u").replace("í", "i") for c in df.columns}
    df = df.rename(columns=normal)
    if "apellido" not in df.columns:
        raise ValueError("El CSV tiene que tener una columna 'apellido' (y 'nombre'; 'dorsal' es opcional).")
    return pd.DataFrame({
        "id": None,
        "Apellido": df["apellido"],
        "Nombre": df["nombre"] if "nombre" in df.columns else "",
        "Dorsal": df["dorsal"] if "dorsal" in df.columns else None,
    })


def nuevos_del_csv(contenido: bytes, jugadores: list[dict]) -> dict:
    """Los jugadores del CSV que todavía no están en el plantel. Devuelve
    {"altas", "repetidos" (cuántos ya estaban), "errores"}."""
    leido = cambios_plantel([], leer_csv(contenido))
    vistos = {_clave(p.get("apellido"), p.get("nombre")) for p in jugadores}
    altas = []
    for a in leido["altas"]:
        clave = _clave(a["apellido"], a["nombre"])
        if clave not in vistos:
            vistos.add(clave)   # tampoco dos veces la misma fila del archivo
            altas.append(a)
    return {"altas": altas, "repetidos": len(leido["altas"]) - len(altas), "errores": leido["errores"]}


def _clave(apellido: str | None, nombre: str | None) -> tuple[str, str]:
    return (apellido or "").lower(), (nombre or "").lower()
