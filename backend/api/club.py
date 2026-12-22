"""Lo del club: semáforo, plantel, equipos y usuarios."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.sesion import NombrePartido, UsuarioActual, cerrar_sesiones, con_permiso
from src.db import plantel, registro_repo, roster_repo, semaforo_repo, team_repo, usuarios_repo

router = APIRouter()
QuienVeSemaforo = Annotated[dict, Depends(con_permiso("ver_semaforo"))]
QuienCalifica = Annotated[dict, Depends(con_permiso("calificar_semaforo"))]
QuienArmaPlantel = Annotated[dict, Depends(con_permiso("gestionar_plantel"))]
QuienArmaPartido = Annotated[dict, Depends(con_permiso("gestionar_partido"))]
Admin = Annotated[dict, Depends(con_permiso("administrar_usuarios"))]


# ── Equipos y plantel ───────────────────────────────────────
class EquipoClub(BaseModel):
    id: int
    nombre: str


class EquipoNuevo(BaseModel):
    nombre: str = Field(min_length=1, max_length=80, pattern=r"\S")


class JugadorNuevo(BaseModel):
    apellido: str = Field(min_length=1, max_length=60, pattern=r"\S")
    nombre: str = Field("", max_length=60)
    dorsal: int | None = Field(None, ge=0, le=99)


class JugadorPlantel(BaseModel):
    id: int
    apellido: str
    nombre: str
    dorsal: int | None


class Csv(BaseModel):
    contenido: str = Field(max_length=200_000)


class Importados(BaseModel):
    agregados: int
    repetidos: int
    errores: list[str]


def _equipo(equipo_id: int) -> dict:
    for e in team_repo.list_teams():
        if e["id"] == equipo_id:
            return {"id": e["id"], "nombre": e["name"]}
    raise HTTPException(404, "Ese equipo no existe.")


def _del_plantel(equipo_id: int, jugador_id: int) -> dict:
    for j in roster_repo.list_players_raw(equipo_id):
        if j["id"] == jugador_id:
            return j
    raise HTTPException(404, "Ese jugador ya no está en el plantel. Actualizá la lista.")


def _publico(j: dict) -> dict:
    return {"id": j["id"], "apellido": j["apellido"] or j["full_name"], "nombre": j["nombre"] or "",
            "dorsal": j["jersey_number"]}


_SIN_CAMBIOS = {"altas": [], "ediciones": [], "bajas": []}


@router.get("/api/equipos", response_model=list[EquipoClub])
def equipos(_usuario: UsuarioActual):
    return [{"id": e["id"], "nombre": e["name"]} for e in team_repo.list_teams()]


@router.post("/api/equipos", response_model=EquipoClub, status_code=201)
def crear_equipo(usuario: QuienArmaPlantel, equipo: EquipoNuevo):
    nombre = equipo.nombre.strip()
    try:
        id_ = team_repo.create_team(nombre)
    except ValueError as e:
        raise HTTPException(409, str(e)) from None
    registro_repo.registrar("equipo_creado", usuario, objetivo=nombre)
    return {"id": id_, "nombre": nombre}


@router.get("/api/equipos/{equipo_id}/plantel", response_model=list[JugadorPlantel])
def ver_plantel(_usuario: QuienVeSemaforo, equipo_id: int):
    _equipo(equipo_id)
    return [_publico(j) for j in roster_repo.list_players_raw(equipo_id)]


@router.post("/api/equipos/{equipo_id}/plantel", status_code=204)
def agregar_jugador(usuario: QuienArmaPlantel, equipo_id: int, jugador: JugadorNuevo):
    _equipo(equipo_id)
    plantel.aplicar(equipo_id, {**_SIN_CAMBIOS, "altas": [_limpio(jugador)]}, usuario)


@router.post("/api/equipos/{equipo_id}/plantel/csv", response_model=Importados)
def importar_plantel(usuario: QuienArmaPlantel, equipo_id: int, archivo: Csv):
    """Agrega los que faltan; no borra ni corrige a nadie."""
    _equipo(equipo_id)
    try:
        leidos = plantel.nuevos_del_csv(archivo.contenido.encode(), roster_repo.list_players_raw(equipo_id))
    except ValueError as e:
        raise HTTPException(409, str(e)) from None
    plantel.aplicar(equipo_id, {**_SIN_CAMBIOS, "altas": leidos["altas"]}, usuario)
    return {"agregados": len(leidos["altas"]), "repetidos": leidos["repetidos"], "errores": leidos["errores"]}


@router.put("/api/equipos/{equipo_id}/plantel/{jugador_id}", status_code=204)
def corregir_jugador(usuario: QuienArmaPlantel, equipo_id: int, jugador_id: int, jugador: JugadorNuevo):
    antes = _del_plantel(equipo_id, jugador_id)
    plantel.aplicar(equipo_id, {**_SIN_CAMBIOS, "ediciones": [{"id": jugador_id, **_limpio(jugador), "antes": antes}]},
                    usuario)


@router.delete("/api/equipos/{equipo_id}/plantel/{jugador_id}", status_code=204)
def sacar_jugador(usuario: QuienArmaPlantel, equipo_id: int, jugador_id: int):
    plantel.aplicar(equipo_id, {**_SIN_CAMBIOS, "bajas": [_del_plantel(equipo_id, jugador_id)]}, usuario)


def _limpio(j: JugadorNuevo) -> dict:
    return {"apellido": j.apellido.strip(), "nombre": j.nombre.strip(), "dorsal": j.dorsal}


# ── Semáforo ────────────────────────────────────────────────
Valoracion = Literal["bajo", "regular", "destacado"]
Funcion = Literal["dt", "ayudante", "coordinador"]


class MinutosCargados(BaseModel):
    valor: int
    autor: str | None
    fecha: str


class ValoracionCargada(BaseModel):
    valor: Valoracion
    autor: str | None
    fecha: str


class FilaSemaforo(JugadorPlantel):
    minutos: MinutosCargados | None
    dt: ValoracionCargada | None
    ayudante: ValoracionCargada | None
    coordinador: ValoracionCargada | None


class CambioSemaforo(BaseModel):
    fecha: str
    autor: str | None
    jugador: str
    que: Literal["minutos", "dt", "ayudante", "coordinador"]
    valor: str | None = Field(description="None: lo borró")


class Semaforo(BaseModel):
    partido: str
    dos_tiempos: bool
    equipo: EquipoClub | None
    jugadores: list[FilaSemaforo]
    historial: list[CambioSemaforo]


class IdEquipo(BaseModel):
    equipo_id: int


class Minutos(BaseModel):
    minutos: int | None = Field(ge=0, le=semaforo_repo.MAX_MINUTOS)


class ValoracionNueva(BaseModel):
    valor: Valoracion | None


def _cargado(fila: dict | None, campo: str) -> dict | None:
    if fila is None or fila[campo] is None:
        return None
    return {"valor": fila[campo], "autor": fila["created_by"], "fecha": fila["created_at"]}


@router.get("/api/partidos/{match_name}/semaforo", response_model=Semaforo)
def semaforo(_usuario: QuienVeSemaforo, match_name: NombrePartido):
    partido, asignado = semaforo_repo.clave_partido(match_name), team_repo.get_match_team(match_name)
    estado = semaforo_repo.planilla(partido)
    return {
        "partido": partido, "dos_tiempos": partido != match_name,
        "equipo": asignado and {"id": asignado["team_id"], "nombre": asignado["team_name"]},
        "jugadores": [{**_publico(j), "minutos": _cargado(estado.get(j["id"], {}).get("minutos"), "minutos"),
                       **{f: _cargado(estado.get(j["id"], {}).get(f), "rating") for f in usuarios_repo.FUNCIONES}}
                      for j in (roster_repo.list_players_raw(asignado["team_id"]) if asignado else [])],
        "historial": [{"fecha": h["created_at"], "autor": h["created_by"], "jugador": h["jugador"],
                       "que": h["que"].lower(), "valor": h["valor"]} for h in semaforo_repo.historial(partido)],
    }


@router.put("/api/partidos/{match_name}/equipo", status_code=204)
def asignar_equipo(_usuario: QuienArmaPartido, match_name: NombrePartido, datos: IdEquipo):
    """El equipo del club que jugó; vale para los dos tiempos."""
    team_repo.asignar_equipo(match_name, _equipo(datos.equipo_id)["id"])


def _del_partido(match_name: str, jugador_id: int) -> dict:
    asignado = team_repo.get_match_team(match_name)
    if asignado is None:
        raise HTTPException(409, "El partido no tiene equipo asignado.")
    return _del_plantel(asignado["team_id"], jugador_id)


@router.put("/api/partidos/{match_name}/semaforo/{jugador_id}/minutos", status_code=204)
def cargar_minutos(usuario: QuienCalifica, match_name: NombrePartido, jugador_id: int, datos: Minutos):
    jugador = _del_partido(match_name, jugador_id)
    semaforo_repo.guardar_minutos(semaforo_repo.clave_partido(match_name), jugador_id, jugador["full_name"],
                                  datos.minutos, usuario["usuario"])


@router.put("/api/partidos/{match_name}/semaforo/{jugador_id}/valoracion", status_code=204)
def valorar(usuario: QuienCalifica, match_name: NombrePartido, jugador_id: int, datos: ValoracionNueva):
    """En la columna de la función de quien está ingresado: no se elige."""
    if usuario["funcion"] is None:
        raise HTTPException(403, "Para valorar, el administrador te tiene que asignar una función.")
    jugador = _del_partido(match_name, jugador_id)
    semaforo_repo.guardar_valoracion(semaforo_repo.clave_partido(match_name), jugador_id, jugador["full_name"],
                                     usuario["funcion"], datos.valor, usuario["usuario"])


# ── Usuarios ────────────────────────────────────────────────
Rol = Literal["admin", "analyst", "coach", "viewer"]


class Cuenta(BaseModel):
    id: int
    usuario: str
    nombre: str
    rol: Rol
    funcion: Funcion | None
    activo: bool
    ultimo_ingreso: str | None


class CuentaNueva(BaseModel):
    usuario: str = Field(min_length=1, max_length=100)
    nombre: str = Field(min_length=1, max_length=100)
    rol: Rol
    funcion: Funcion | None = None
    contrasena: str = Field(max_length=200)


class CuentaEditada(BaseModel):
    rol: Rol
    funcion: Funcion | None
    activo: bool


class ContrasenaNueva(BaseModel):
    contrasena: str = Field(max_length=200)


class Registro(BaseModel):
    fecha: str
    autor: str
    accion: str
    sobre: str | None
    detalle: str | None


def _cuenta(cuenta_id: int) -> dict:
    cuenta = usuarios_repo.obtener(cuenta_id)
    if cuenta is None:
        raise HTTPException(404, "Ese usuario no existe.")
    return cuenta


@router.get("/api/usuarios", response_model=list[Cuenta])
def usuarios(_admin: Admin):
    return usuarios_repo.listar()


@router.post("/api/usuarios", response_model=Cuenta, status_code=201)
def crear_usuario(admin: Admin, c: CuentaNueva):
    try:
        return usuarios_repo.crear_usuario(c.usuario, c.nombre, c.rol, c.contrasena, actor=admin, funcion=c.funcion)
    except ValueError as e:
        raise HTTPException(409, str(e)) from None


@router.put("/api/usuarios/{cuenta_id}", status_code=204)
def editar_usuario(admin: Admin, cuenta_id: int, c: CuentaEditada):
    antes = _cuenta(cuenta_id)
    if cuenta_id == admin["id"] and (c.rol != antes["rol"] or not c.activo):
        raise HTTPException(409, "No podés cambiar tu propio rol ni desactivarte.")
    try:
        usuarios_repo.cambiar_rol(cuenta_id, c.rol, actor=admin)
        usuarios_repo.cambiar_funcion(cuenta_id, c.funcion, actor=admin)
        usuarios_repo.cambiar_activo(cuenta_id, c.activo, actor=admin)
    except ValueError as e:
        raise HTTPException(409, str(e)) from None


@router.put("/api/usuarios/{cuenta_id}/contrasena", status_code=204)
def poner_contrasena(admin: Admin, cuenta_id: int, datos: ContrasenaNueva):
    """Para quien se la olvidó. Cierra las sesiones que tuviera abiertas."""
    _cuenta(cuenta_id)
    try:
        usuarios_repo.cambiar_contrasena(cuenta_id, datos.contrasena, actor=admin)
    except ValueError as e:
        raise HTTPException(409, str(e)) from None
    if cuenta_id != admin["id"]:
        cerrar_sesiones(cuenta_id)


@router.get("/api/registro", response_model=list[Registro])
def registro(_admin: Admin):
    return [{"fecha": f["fecha"], "autor": f["actor"], "accion": registro_repo.ACCIONES.get(f["accion"], f["accion"]),
             "sobre": f["objetivo"], "detalle": f["detalle"]} for f in registro_repo.listar(limite=300)]
