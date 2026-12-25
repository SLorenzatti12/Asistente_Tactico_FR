"""La página de presentación (`landing/`) en un navegador: que abra, que se pueda usar y que no pida nada afuera.

Necesita la página compilada (`npm ci && npm run build` en landing/) y Chromium; sin eso, se saltea.
La escena 3D corre igual en una máquina sin placa gráfica, pero lento: por eso los plazos son largos."""
import functools
import http.server
import json
import threading
import time
from pathlib import Path

import pytest

LANDING = Path(__file__).resolve().parents[1] / "landing"
sync_api = pytest.importorskip("playwright.sync_api")
compilada = pytest.mark.skipif(not (LANDING / "dist/index.html").is_file(), reason="falta compilar landing/")


class _Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


@pytest.fixture(scope="module")
def direccion():
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Silencioso, directory=LANDING / "dist"))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_port}/"
    servidor.shutdown()


def _hasta(condicion, plazo=60):
    limite = time.time() + plazo
    while not condicion():
        assert time.time() < limite, "no pasó a tiempo"
        time.sleep(0.1)


def _ir(pagina, seccion):
    pagina.evaluate("id => document.getElementById(id).scrollIntoView({ behavior: 'instant' })", seccion)


@compilada
@pytest.mark.parametrize("ancho,alto", [(1440, 900), (390, 844)])
def test_la_pagina_se_puede_recorrer(direccion, ancho, alto):
    errores, afuera = [], []
    with sync_api.sync_playwright() as pw:
        navegador = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        # Con menos movimiento solo se dibuja lo que cambia: alcanza con una máquina sin placa gráfica.
        pagina = navegador.new_page(viewport={"width": ancho, "height": alto}, reduced_motion="reduce")
        pagina.on("pageerror", lambda e: errores.append(str(e)))
        pagina.on("request", lambda r: r.url.startswith((direccion, "data:", "blob:")) or afuera.append(r.url))
        pagina.goto(direccion)
        _hasta(lambda: pagina.evaluate("document.documentElement.dataset.escena") == "lista")

        for i in range(pagina.locator("[data-parada]").count()):
            pagina.evaluate("i => scrollTo({ top: document.querySelectorAll('[data-parada]')[i].offsetTop, behavior: 'instant' })", i)
            lugar = pagina.locator("[data-parada]").nth(i).get_attribute("data-parada")
            _hasta(lambda: pagina.locator("#lugar").text_content() == lugar)
        assert pagina.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0

        _ir(pagina, "veta")
        _hasta(lambda: pagina.locator("#lugar").text_content() == "La veta")
        antes = pagina.locator("#detalle").text_content()
        pagina.click("#siguiente")
        assert pagina.locator("#detalle").text_content() != antes

        _ir(pagina, "inicio")
        pagina.get_by_role("button", name="Ver el video, 30 s").first.click()
        assert pagina.locator("dialog a[download]").is_visible()
        pagina.click("#cerrar")
        assert not pagina.locator("dialog").is_visible()
        navegador.close()
    assert not errores and not afuera


def test_los_datos_son_del_partido_simulado():
    """El repositorio y la página son públicos: solo puede salir el partido inventado, y sin nombres."""
    datos = json.loads((LANDING / "src/datos.json").read_text())
    assert set(datos) == {"hz", "paso", "duracion", "gente", "veta", "tags", "paradas"}
    assert len(datos["gente"]) == 22 and all(set(j) == {"n", "local", "arquero", "x", "y"} for j in datos["gente"])
    assert 'demo_t1' in (LANDING / "herramientas/exportar.py").read_text()
