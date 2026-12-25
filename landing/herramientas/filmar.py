"""
Filma la escena de la página: el fondo del inicio y el video de 30 segundos.
============================================================================
Los dos salen de la misma escena 3D (`pelicula.html`), cuadro por cuadro, así que no dependen de
la velocidad de la máquina. Los .mp4 no van a Git: quedan en `landing/public/` y se rehacen con esto.

    cd landing && npm run dev -- --port 5190        # en otra terminal
    python3 herramientas/filmar.py fondo            # public/fondo.mp4 y fondo.jpg
    python3 herramientas/filmar.py veta             # veta_mudo.mp4 y public/veta.jpg
    python3 herramientas/sonido.py                  # le pone el sonido: public/veta.mp4
    python3 herramientas/filmar.py veta --cuadros 3 9.4 17.8 --salida /tmp/prueba   # solo esos segundos

Necesita ffmpeg, playwright (backend/requirements-tests.txt) y, para `veta`, las imágenes de la
interfaz que saca interfaz.py.
"""
import argparse
import subprocess
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

PUBLICO = Path(__file__).resolve().parents[1] / "public"
CUADROS = {"fondo": 30, "veta": 60}
CALIDAD = {"fondo": "23", "veta": "19"}
# El fondo se funde con la escena 3D, así que declara la misma curva que ella (sRGB); si no, Safari lo muestra más oscuro.
CURVA = {"fondo": "iec61966-2-1", "veta": "bt709"}
PORTADA = {"fondo": 3.0, "veta": 9.6}   # segundo que se guarda como imagen


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("que", choices=CUADROS)
    p.add_argument("--url", default="http://127.0.0.1:5190/pelicula.html")
    p.add_argument("--cuadros", type=float, nargs="*", help="guardar solo estos segundos, como imagen")
    p.add_argument("--desde", type=float, default=0)
    p.add_argument("--hasta", type=float)
    p.add_argument("--salida", type=Path, default=PUBLICO)
    a = p.parse_args()
    a.salida.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        navegador = pw.chromium.launch(args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"])
        pagina = navegador.new_page(viewport={"width": 1920, "height": 1080})
        pagina.on("pageerror", lambda e: print("ERROR", e))
        pagina.goto(a.url)
        while not pagina.evaluate("window.listo === true"):
            time.sleep(.2)

        def cuadro(t: float, **formato) -> bytes:
            pagina.evaluate("([q, t]) => window.pintar(q, t)", [a.que, t])
            return pagina.screenshot(**formato)

        if a.cuadros is not None:
            for t in a.cuadros:
                (a.salida / f"{a.que}_{t:06.2f}.png").write_bytes(cuadro(t))
            return
        fps, hasta = CUADROS[a.que], a.hasta or pagina.evaluate("window.duracion")[a.que]
        mudo = Path(__file__).parent / "veta_mudo.mp4" if a.que == "veta" else a.salida / "fondo.mp4"   # el mudo no se publica
        ff = subprocess.Popen([
            "ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-r", str(fps), "-i", "-",
            "-vf", f"scale=in_range=full:in_color_matrix=bt601:out_range=tv:out_color_matrix=bt709,format=yuv420p,setparams=color_primaries=bt709:color_trc={CURVA[a.que]}:colorspace=bt709",
            "-c:v", "libx264", "-preset", "slow", "-crf", CALIDAD[a.que], "-color_primaries", "bt709", "-color_trc", CURVA[a.que],
            "-colorspace", "bt709", "-x264-params", "aq-mode=3:chroma-qp-offset=-6", "-movflags", "+faststart", str(mudo)], stdin=subprocess.PIPE)
        inicio, primero, total = time.time(), round(a.desde * fps), round(hasta * fps)
        for n in range(primero, total):
            ff.stdin.write(cuadro(n / fps, type="jpeg", quality=97))
            if n % 120 == 0:
                print(f"{n}/{total} cuadros, {time.time() - inicio:.0f} s", flush=True)
        ff.stdin.close()
        ff.wait()
        (a.salida / f"{a.que}.jpg").write_bytes(cuadro(PORTADA[a.que], type="jpeg", quality=86))
        print(f"{mudo.name}: {total - primero} cuadros en {time.time() - inicio:.0f} s")


if __name__ == "__main__":
    main()
