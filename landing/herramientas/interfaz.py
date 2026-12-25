"""
Las imágenes de la interfaz real que usa el video: la Mesa táctica andando y alguien calificando un momento.
============================================================================================================
Corre contra una COPIA del repositorio con el partido simulado: crea un usuario de prueba y borra las
calificaciones que haya. Se niega a correr si la carpeta tiene algún partido que no sea el simulado.

    git worktree add /tmp/veta && (cd /tmp/veta/frontend && npm ci && npm run build)
    (cd /tmp/veta && python3 backend/scripts/crear_demo.py)
    python3 herramientas/interfaz.py /tmp/veta      # → herramientas/interfaz/*.jpg (no van a Git)
"""
import os
import secrets
import sqlite3
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

SALIDA = Path(__file__).parent / "interfaz"
COMENTARIO = "Queda lejos y deja un hueco en el medio. Mostrarlo en la charla."


def main() -> None:
    copia = Path(sys.argv[1]).resolve()
    ajenos = [p.name for p in (copia / "data/outputs").glob("*_field.parquet") if not p.name.startswith("demo_")]
    if ajenos or not (copia / "data/outputs/demo_t1_coords_field.parquet").is_file():
        sys.exit(f"Hace falta una copia que tenga solo el partido simulado. Sobran: {ajenos}")
    sys.path.insert(0, str(copia / "backend"))
    from src.db import usuarios_repo

    usuario, clave = f"dt_{secrets.token_hex(2)}", secrets.token_urlsafe(12)
    usuarios_repo.init_usuarios_table()
    usuarios_repo.crear_usuario(usuario, "Cuerpo técnico", "coach", clave, funcion="dt")
    with sqlite3.connect(copia / "data/db/analizador.sqlite") as base:
        base.execute("delete from patrones_revision")
    SALIDA.mkdir(exist_ok=True)
    api = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.main:app", "--app-dir", "backend", "--port", "8011"], cwd=copia, env=os.environ)
    try:
        for _ in range(80):
            try:
                urllib.request.urlopen("http://127.0.0.1:8011/")
                break
            except OSError:
                time.sleep(.3)
        with sync_playwright() as pw:
            pagina = pw.chromium.launch().new_page(viewport={"width": 1440, "height": 810}, device_scale_factor=2)

            def foto(nombre: str) -> None:
                pagina.screenshot(path=SALIDA / f"{nombre}.jpg", type="jpeg", quality=94, caret="initial")

            pagina.goto("http://127.0.0.1:8011/")
            pagina.locator("input").first.fill(usuario)
            pagina.locator("input[type=password]").fill(clave)
            pagina.keyboard.press("Enter")
            pagina.wait_for_timeout(3000)
            for k in range(75):   # tres segundos, desde el comienzo del clip de 1:34
                pagina.evaluate("""t => new Promise(r => { const v = document.querySelector("video");
                    v.addEventListener("seeked", () => requestAnimationFrame(() => requestAnimationFrame(r)), { once: true }); v.currentTime = t; })""", 89.02 + k / 25)
                foto(f"mesa_{k:03d}")
            pagina.get_by_role("link", name="Patrones", exact=True).first.click()
            pagina.wait_for_timeout(4000)
            foto("patrones_000")
            pagina.locator("text=/^Útil$/").nth(6).click()   # los seis primeros son de los tramos; este, el del momento
            pagina.wait_for_timeout(900)
            foto("patrones_001")
            pagina.locator("input[type=text]:visible, textarea:visible, input:not([type]):visible").first.click()
            for i, letra in enumerate(COMENTARIO):
                pagina.keyboard.type(letra)
                foto(f"patrones_{i + 2:03d}")
    finally:
        api.terminate()


if __name__ == "__main__":
    main()
