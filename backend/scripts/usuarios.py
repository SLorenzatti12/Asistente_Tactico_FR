"""
Usuarios del dashboard — alta y mantenimiento por consola
===========================================================
El primer administrador se crea acá; después, el admin da de alta y
administra al resto desde la vista "Usuarios" del dashboard. Las
contraseñas se piden por teclado (nunca como argumento, para que no queden
en el historial de la terminal).

Ejemplos:
    python3 backend/scripts/usuarios.py crear santi --nombre "Santiago Lorenzatti" --rol admin
    python3 backend/scripts/usuarios.py listar
    python3 backend/scripts/usuarios.py contrasena santi        # si alguien se olvidó la suya (y lo desbloquea)
    python3 backend/scripts/usuarios.py registro                # últimos accesos y cambios
    python3 backend/scripts/usuarios.py demo                    # un usuario de prueba por rol (instalación de prueba)

Roles: admin, analyst (analista), coach (cuerpo técnico), viewer (solo lectura).
"""

import argparse
import getpass
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.db import registro_repo, usuarios_repo  # noqa: E402


def _pedir_contrasena() -> str:
    while True:
        c1 = getpass.getpass("Contraseña: ")
        error = usuarios_repo.validar_contrasena(c1)
        if error:
            print(f"  {error}")
            continue
        if getpass.getpass("Repetila: ") != c1:
            print("  No coinciden, probá de nuevo.")
            continue
        return c1


# Usuarios de prueba, uno por rol: para una instalación de prueba o la
# defensa, no para la laptop del club (ahí, cada persona con su usuario).
_DEMO = [("admin_demo", "Admin de prueba", "admin", None),
         ("analista_demo", "Analista de prueba", "analyst", None),
         ("dt_demo", "DT de prueba", "coach", "dt"),
         ("ayudante_demo", "Ayudante de prueba", "coach", "ayudante"),
         ("coordinador_demo", "Coordinador de prueba", "coach", "coordinador"),
         ("lector_demo", "Solo lectura de prueba", "viewer", None)]


def _demo() -> None:
    print("Usuarios de prueba (las contraseñas se muestran una sola vez; no quedan guardadas en claro):\n")
    for usuario, nombre, rol, funcion in _DEMO:
        if usuarios_repo.obtener_por_usuario(usuario) is not None:
            print(f"  {usuario:<15} ya existe — para otra contraseña: python3 backend/scripts/usuarios.py contrasena {usuario}")
            continue
        clave = secrets.token_urlsafe(9)
        usuarios_repo.crear_usuario(usuario, nombre, rol, clave, funcion=funcion)
        extra = f" ({usuarios_repo.FUNCIONES[funcion]})" if funcion else ""
        print(f"  {usuario:<17} {usuarios_repo.ROLES[rol] + extra:<36} contraseña: {clave}")
    print("\nPara sacarlos después: desactivarlos desde la vista Usuarios del dashboard.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Usuarios del dashboard",
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = parser.add_subparsers(dest="comando", required=True)
    crear = sub.add_parser("crear", help="Alta de un usuario")
    crear.add_argument("usuario")
    crear.add_argument("--nombre", required=True)
    crear.add_argument("--rol", default="admin", choices=list(usuarios_repo.ROLES))
    crear.add_argument("--funcion", choices=list(usuarios_repo.FUNCIONES),
                       help="Función en el cuerpo técnico: su columna de valoración en el semáforo")
    sub.add_parser("listar", help="Lista los usuarios")
    registro = sub.add_parser("registro", help="Últimos accesos y cambios")
    registro.add_argument("-n", type=int, default=40, help="Cuántas filas (default 40)")
    sub.add_parser("demo", help="Crea un usuario de prueba por rol, con contraseñas al azar (solo para probar)")
    contrasena = sub.add_parser("contrasena", help="Pone una contraseña nueva")
    contrasena.add_argument("usuario")
    args = parser.parse_args()

    usuarios_repo.init_usuarios_table()
    if args.comando == "registro":
        for f in reversed(registro_repo.listar(limite=args.n)):
            print(f"{f['fecha'].replace('T', ' ')}  {f['actor']:<14} "
                  f"{registro_repo.ACCIONES.get(f['accion'], f['accion']):<42} {f['objetivo'] or '':<16} {f['detalle'] or ''}")
        return
    if args.comando == "demo":
        _demo()
        return
    if args.comando == "listar":
        usuarios = usuarios_repo.listar()
        if not usuarios:
            print("No hay usuarios. Creá el primer admin con: python3 backend/scripts/usuarios.py crear <usuario> --nombre \"...\"")
        for u in usuarios:
            estado = "activo" if u["activo"] else "desactivado"
            funcion = usuarios_repo.FUNCIONES.get(u.get("funcion"), "")
            print(f"- {u['usuario']:<16} {u['nombre']:<28} {usuarios_repo.ROLES[u['rol']]:<16} {funcion:<18} {estado:<12} "
                  f"último ingreso: {u['ultimo_ingreso'] or '—'}")
        return

    if args.comando == "crear":
        try:
            u = usuarios_repo.crear_usuario(args.usuario, args.nombre, args.rol, _pedir_contrasena(),
                                            funcion=args.funcion)
        except ValueError as e:
            sys.exit(f"[ERROR] {e}")
        print(f"✅ Usuario '{u['usuario']}' creado ({usuarios_repo.ROLES[u['rol']]}).")
        return

    u = usuarios_repo.obtener_por_usuario(args.usuario)
    if u is None:
        sys.exit(f"[ERROR] No existe el usuario '{args.usuario}'.")
    usuarios_repo.cambiar_contrasena(u["id"], _pedir_contrasena())
    print(f"✅ Contraseña de '{u['usuario']}' actualizada.")


if __name__ == "__main__":
    main()
