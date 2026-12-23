"""
Publicar en el servidor un partido procesado en esta laptop
============================================================
    python3 backend/scripts/publicar.py "<partido>" --servidor usuario@direccion

Sube por ssh las posiciones y el video anotado de cada tiempo, y da de alta el
partido allá (docs/despliegue.md). `<partido>` es el nombre registrado con
partidos.py, o el de un video suelto. Los tags, el plantel y el semáforo no se
suben: una vez publicado, el partido se trabaja en el servidor. Volver a
publicarlo reemplaza los archivos y conserva lo que se cargó allá.
"""
import argparse
import shlex
import subprocess
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import partidos  # noqa: E402
from src.db import partido_repo  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Publicar un partido en el servidor",
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument("partido")
    parser.add_argument("--servidor", required=True, help="usuario@direccion, como para entrar por ssh")
    parser.add_argument("--carpeta", default="veta", help="Dónde está instalado allá (default: veta)")
    args = parser.parse_args()

    partido_repo.init_partidos_table()
    registrados = partido_repo.list_partidos().get(args.partido)
    procesados = partidos.procesados()
    tiempos = [t for t in registrados or [{"match_name": args.partido}] if t["match_name"] in procesados]
    if not tiempos:
        sys.exit(f"[ERROR] No hay ningún video procesado de «{args.partido}» (ver python3 backend/scripts/partidos.py listar)")
    archivos = []
    for t in tiempos:
        video = partidos.video_anotado(t["match_name"])
        archivos.append(procesados[t["match_name"]])
        if video.is_file():
            archivos.append(video)
        else:
            print(f"[AVISO] {t['match_name']} no tiene video anotado: se publica sin video.")

    # Se descomprime aparte y se mueve al final: si la conexión se corta, el partido que ya estaba no se rompe.
    pasos = ["set -e", "d=$(mktemp -d data/outputs/.subida.XXXXXX)", """trap 'rm -r "$d"' EXIT""", 'tar -x -C "$d"',
             f'(cd "$d" && mv -f {shlex.join(a.name for a in archivos)} ..)']
    if registrados:
        opciones = [x for t in tiempos for x in (f"--t{t['tiempo']}", t["match_name"])]
        pasos.append(shlex.join(["python3", "backend/scripts/partidos.py", "alta", args.partido, *opciones]))
    remoto = f"cd {shlex.quote(args.carpeta)} && docker compose exec -T api sh -c {shlex.quote(chr(10).join(pasos))}"
    print(f"Subiendo {sum(a.stat().st_size for a in archivos) / 1e6:.0f} MB…", flush=True)
    ssh = subprocess.Popen(["ssh", args.servidor, remoto], stdin=subprocess.PIPE)
    try:
        with ssh.stdin, tarfile.open(fileobj=ssh.stdin, mode="w|") as paquete:
            for a in archivos:
                paquete.add(a, a.name)
    except BrokenPipeError:
        pass   # ssh terminó antes: el motivo ya lo mostró
    if ssh.wait() != 0:
        sys.exit("[ERROR] No se publicó. En el servidor no cambió ningún archivo, salvo que el error sea del alta del partido.")
    print("Publicado.")


if __name__ == "__main__":
    main()
