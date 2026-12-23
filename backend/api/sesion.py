"""Ingreso, sesión y permisos de la API. Las reglas son las del dashboard (usuarios_repo)."""
import logging
import os
import secrets
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from src import partidos
from src.db import registro_repo, respaldo, usuarios_repo

router = APIRouter()
COOKIE = "veta_sesion"

# shortcut: en memoria, así que al reiniciar la API hay que volver a ingresar; pasar a la base si corre en más de un proceso.
_sesiones: dict[str, dict] = {}   # token → {"usuario_id", "ultima"}

# Instalación para mostrar el sistema (VETA_DEMO=1): cualquiera entra sin contraseña
# como este usuario de solo lectura. Si hay un partido que no es el simulado, no se puede:
# en esos videos hay personas reales.
INVITADO = "invitado"


class Credenciales(BaseModel):
    usuario: str = Field(max_length=100)
    contrasena: str = Field(max_length=200)


class Usuario(BaseModel):
    usuario: str
    nombre: str
    rol: Literal["admin", "analyst", "coach", "viewer"]
    funcion: str | None
    permisos: list[str]


class ContrasenaPropia(BaseModel):
    actual: str = Field(max_length=200)
    nueva: str = Field(max_length=200)


def _usuario_publico(u: dict) -> dict:
    return {**u, "permisos": sorted(usuarios_repo.PERMISOS[u["rol"]])}


def usuario_actual(veta_sesion: Annotated[str | None, Cookie()] = None) -> dict:
    """El usuario de la sesión; 401 si no hay, venció o lo desactivaron. Se
    relee de la base en cada pedido, y cada pedido cuenta como actividad."""
    sesion = _sesiones.get(veta_sesion or "")
    usuario = usuarios_repo.obtener(sesion["usuario_id"]) if sesion else None
    if sesion and usuario and usuario["activo"]:
        if time.time() - sesion["ultima"] <= usuarios_repo.INACTIVIDAD_MAX_MIN * 60:
            sesion["ultima"] = time.time()
            return usuario
        registro_repo.registrar("sesion_vencida", usuario, objetivo=usuario["usuario"],
                                detalle=f"{usuarios_repo.INACTIVIDAD_MAX_MIN} min sin actividad")
    _sesiones.pop(veta_sesion or "", None)
    raise HTTPException(401, "Ingresá para continuar.")


def con_permiso(permiso: str):
    def verificar(usuario: Annotated[dict, Depends(usuario_actual)]) -> dict:
        if not usuarios_repo.puede(usuario["rol"], permiso):
            raise HTTPException(403, "Tu rol no puede hacer esto.")
        return usuario
    return verificar


UsuarioActual = Annotated[dict, Depends(usuario_actual)]
QuienTaguea = Annotated[dict, Depends(con_permiso("taguear"))]


def _abrir_sesion(usuario: dict, pedido: Request, response: Response) -> dict:
    ahora = time.time()
    # Quien cierra la pestaña sin salir deja su sesión: acá se limpian las vencidas.
    for token in [t for t, s in list(_sesiones.items()) if ahora - s["ultima"] > usuarios_repo.INACTIVIDAD_MAX_MIN * 60]:
        _sesiones.pop(token, None)
    token = secrets.token_urlsafe(32)
    _sesiones[token] = {"usuario_id": usuario["id"], "ultima": ahora}
    # `secure` solo con https (en la laptop es http). SameSite evita que otra página use la sesión.
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=pedido.url.scheme == "https")
    return _usuario_publico(usuario)


def _origen(pedido: Request) -> str | None:
    return pedido.client.host if pedido.client else None


@router.post("/api/sesion", response_model=Usuario)
def ingresar(credenciales: Credenciales, pedido: Request, response: Response):
    try:
        usuario = usuarios_repo.verificar(credenciales.usuario, credenciales.contrasena, _origen(pedido))
    except usuarios_repo.IngresoBloqueado as e:
        raise HTTPException(429, str(e)) from None
    if usuario is None:
        raise HTTPException(401, "Usuario o contraseña incorrectos, o el usuario está desactivado.")
    try:
        respaldo.respaldo_si_corresponde()
    except Exception:  # noqa: BLE001 — un respaldo fallido no puede dejar afuera al usuario
        logging.getLogger("uvicorn.error").exception("No se pudo hacer el respaldo diario de la base")
    return _abrir_sesion(usuario, pedido, response)


def _invitado() -> dict | None:
    if os.environ.get("VETA_DEMO") != "1" or not all(n.startswith(partidos.PREFIJO_DEMO) for n in partidos.procesados()):
        return None
    usuario = usuarios_repo.obtener_por_usuario(INVITADO)
    return usuario if usuario and usuario["activo"] and usuario["rol"] == "viewer" else None


@router.get("/api/sesion/invitado", response_model=bool)
def hay_demostracion():
    """¿Se puede entrar como invitado? Es lo único que se responde sin sesión."""
    return _invitado() is not None


@router.post("/api/sesion/invitado", response_model=Usuario)
def ingresar_como_invitado(pedido: Request, response: Response):
    usuario = _invitado()
    if usuario is None:
        raise HTTPException(404, "Esta instalación no tiene demostración.")
    registro_repo.registrar("ingreso", usuario, objetivo=INVITADO, origen=_origen(pedido))
    return _abrir_sesion(usuario, pedido, response)


@router.get("/api/sesion", response_model=Usuario)
def quien_soy(usuario: Annotated[dict, Depends(usuario_actual)]):
    return _usuario_publico(usuario)


@router.delete("/api/sesion", status_code=204)
def salir(usuario: Annotated[dict, Depends(usuario_actual)], response: Response,
          veta_sesion: Annotated[str | None, Cookie()] = None):
    _sesiones.pop(veta_sesion, None)
    registro_repo.registrar("salida", usuario, objetivo=usuario["usuario"])
    response.delete_cookie(COOKIE)


def cerrar_sesiones(usuario_id: int, salvo: str | None = None) -> None:
    for token in [t for t, s in _sesiones.items() if s["usuario_id"] == usuario_id and t != salvo]:
        _sesiones.pop(token, None)


@router.put("/api/sesion/contrasena", status_code=204)
def cambiar_mi_contrasena(datos: ContrasenaPropia, usuario: UsuarioActual,
                          veta_sesion: Annotated[str | None, Cookie()] = None):
    if not usuarios_repo.comprobar_contrasena(usuario["id"], datos.actual):
        raise HTTPException(409, "La contraseña actual no es correcta.")
    try:
        usuarios_repo.cambiar_contrasena(usuario["id"], datos.nueva, actor=usuario)
    except ValueError as e:
        raise HTTPException(409, str(e)) from None
    cerrar_sesiones(usuario["id"], salvo=veta_sesion)


def _partido(match_name: str, _usuario: Annotated[dict, Depends(usuario_actual)]) -> str:
    if match_name not in partidos.procesados():
        raise HTTPException(404, "Ese partido no está procesado.")
    return match_name


NombrePartido = Annotated[str, Depends(_partido)]
