"""La interfaz en un navegador de verdad: lo que un test de Python no ve (video, atajos, cancha).

Necesita la interfaz compilada (`npm run build` en frontend/) y el navegador
(`python3 -m playwright install chromium`). Sin la compilación, se saltea."""
import json
import socket
import sys
import threading
import time

import cv2
import numpy as np
import pytest

from api import analisis, sesion
from api import main as api
from src import partidos, procesamiento
from src.db import eventos_repo, partido_repo, revision_patrones_repo, semaforo_repo, usuarios_repo
from src.homography import calibrate
from test_api_analisis import _partido
from test_cargas import PUNTOS, crear_demo

uvicorn = pytest.importorskip("uvicorn")
sync_api = pytest.importorskip("playwright.sync_api")
pytestmark = pytest.mark.skipif(not (api.INTERFAZ / "index.html").is_file(), reason="falta compilar frontend/")
CLAVE, SEGUNDOS = "clave-de-prueba", 200


def _video(ruta) -> None:
    """VP8, que abre cualquier Chromium. El brillo dice el segundo."""
    v = cv2.VideoWriter(str(ruta.with_suffix(".webm")), cv2.VideoWriter_fourcc(*"VP80"), 5, (480, 116))
    assert v.isOpened()
    for i in range(SEGUNDOS * 5):
        v.write(np.full((116, 480, 3), i * 250 // (SEGUNDOS * 5), np.uint8))
    v.release()
    ruta.with_suffix(".webm").rename(ruta)


@pytest.fixture
def direccion(base, tmp_path, monkeypatch):
    monkeypatch.setattr(partidos, "OUTPUTS", tmp_path)
    monkeypatch.setattr(sesion, "_sesiones", {})
    analisis._calculados.cache_clear()
    df = _partido(SEGUNDOS)
    df["cx"], df["feet_y"] = df["field_x"] * 4.7, 20 + df["field_y"]
    df["y1"] = df["feet_y"] - 12
    df.to_parquet(tmp_path / "p_t1_coords_field.parquet")
    espejo = df.assign(field_x=102 - df["field_x"])
    espejo.attrs = df.attrs
    espejo.to_parquet(tmp_path / "p_t2_coords_field.parquet")
    _video(tmp_path / "p_t1_limpio.mp4")
    partido_repo.init_partidos_table()
    partido_repo.set_tiempo("p_t1", "Uno vs Otro", 1)
    partido_repo.set_tiempo("p_t2", "Uno vs Otro", 2)
    for rol in usuarios_repo.ROLES:
        usuarios_repo.crear_usuario(rol, rol, rol, CLAVE, funcion="dt" if rol == "coach" else None)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    servidor = uvicorn.Server(uvicorn.Config(api.app, host="127.0.0.1", port=puerto, log_level="error"))
    hilo = threading.Thread(target=servidor.run)
    hilo.start()
    while not servidor.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{puerto}"
    servidor.should_exit = True
    hilo.join()


@pytest.fixture
def abrir(direccion):
    """abrir(rol) → la página, ya ingresada. Al final comprueba que no hubo errores ni pedidos a otro lado."""
    errores = []
    with sync_api.sync_playwright() as pw:
        navegador = pw.chromium.launch()

        def _abrir(rol, ancho=1440, alto=900):
            pagina = navegador.new_context(viewport={"width": ancho, "height": alto}).new_page()
            pagina.set_default_timeout(15_000)
            pagina.on("pageerror", lambda e: errores.append(str(e)))
            pagina.on("console", lambda m: errores.append(m.text)
                      if m.type in ("error", "warning") and "401" not in m.text else None)   # 401: todavía no ingresó
            pagina.on("request", lambda r: errores.append(r.url)
                      if not r.url.startswith((direccion, "data:", "blob:")) else None)
            pagina.goto(direccion)
            pagina.get_by_label("Usuario").fill(rol)
            pagina.get_by_label("Contraseña").fill(CLAVE)
            pagina.get_by_role("button", name="Ingresar").click()
            pagina.locator(".usuario").wait_for()
            return pagina
        yield _abrir
        navegador.close()
    assert not errores


def _esperar(condicion, que, segundos=15):
    limite = time.time() + segundos
    while not condicion():
        assert time.time() < limite, f"no pasó: {que}"
        time.sleep(0.05)


def _hasta(pagina, condicion):
    """Como wait_for_function, que usa eval() y la política de la página no lo permite."""
    _esperar(lambda: pagina.evaluate(condicion), condicion)


def _ir(pagina, vista):
    pagina.locator("header nav").get_by_role("link", name=vista).click()


def _segundo(pagina) -> float:
    return pagina.evaluate("document.querySelector('.mesa video').currentTime")


def _pixeles(pagina) -> str:
    return pagina.evaluate("document.querySelector('.mesa .cancha').toDataURL()")


def test_mesa_tactica(abrir):
    p = abrir("analyst")
    _hasta(p, "document.querySelector('.mesa video')?.readyState >= 2")
    # Reproducir mueve la cancha junto con el video.
    antes = _pixeles(p)
    p.keyboard.press("Space")
    _esperar(lambda: _segundo(p) > 1, "el video avanza")
    p.keyboard.press("Space")
    assert _pixeles(p) != antes
    # Atajos: visitante, primer botón. El tag queda en el segundo que se estaba viendo.
    p.evaluate("document.querySelector('.mesa video').currentTime = 60")
    _esperar(lambda: _segundo(p) == 60, "salta a 60")
    p.keyboard.press("v")
    p.locator(".botonera.away").wait_for()
    _hasta(p, "document.querySelectorAll('.botones button').length > 0")
    p.keyboard.press("1")
    _esperar(lambda: len(eventos_repo.get_events("p_t1")) == 1, "se guarda el tag")
    tag = eventos_repo.get_events("p_t1").iloc[0]
    assert (tag["team"], tag["time_sec"], tag["created_by"]) == ("away", 60, "analyst")
    # Editarlo y borrarlo.
    p.locator(".historial li").hover()
    p.locator(".historial").get_by_role("button", name="Editar").click()
    p.keyboard.press("1")   # con una ventana abierta, los atajos no taguean
    p.locator("dialog").get_by_label("Momento").fill("1:30")
    p.get_by_role("button", name="Guardar").click()
    _esperar(lambda: eventos_repo.get_events("p_t1").iloc[0]["time_sec"] == 90, "se corrige")
    assert len(eventos_repo.get_events("p_t1")) == 1
    p.locator("dialog").wait_for(state="detached")
    p.locator(".historial li").hover()
    p.locator(".historial").get_by_role("button", name="Borrar").click()
    p.locator("dialog").get_by_role("button", name="Borrar").click()
    _esperar(lambda: eventos_repo.get_events("p_t1").empty, "se borra")
    p.locator("dialog").wait_for(state="detached")
    # Juego detenido: un toque al parar y otro al reanudar.
    for t in (100, 112):
        p.evaluate(f"document.querySelector('.mesa video').currentTime = {t}")
        _esperar(lambda: _segundo(p) == t, "salta")
        p.keyboard.press("d")
        _esperar(lambda: len(eventos_repo.get_paradas("p_t1", solo_cerradas=t == 112)) == 1, "se guarda la parada")
    # Botones propios.
    p.get_by_role("button", name="Editar los botones").click()
    p.get_by_role("button", name="Agregar botón").click()
    p.get_by_label("Nombre").fill("Saque largo")
    p.get_by_role("button", name="Agregar", exact=True).click()
    p.locator(".lista-botones").get_by_text("Saque largo").wait_for()
    p.get_by_role("button", name="Subir Saque largo").click()
    _esperar(lambda: eventos_repo.get_event_types_for_team("away")[-1]["name"] != "Saque largo", "sube un lugar")


def test_las_marcas_del_video_se_pueden_sacar(abrir):
    p = abrir("viewer")
    p.locator(".mesa .video canvas").wait_for()
    vacio = """(() => { const c = document.querySelector('.mesa .video canvas');
        return c.toDataURL() === Object.assign(document.createElement('canvas'), { width: c.width, height: c.height }).toDataURL(); })()"""
    _hasta(p, f"!{vacio}")
    p.get_by_role("button", name="Marcas").click()
    _hasta(p, vacio)


def test_la_mesa_entra_en_una_pantalla(abrir):
    """Con muchos tags la página se estiraba varias pantallas para abajo, vacía."""
    for t in range(60):
        eventos_repo.save_event("p_t1", "Presión", t, "home", "admin")
    p = abrir("admin")
    p.locator(".historial li").nth(59).wait_for(state="attached")
    for ancho, alto in ((1680, 824), (1440, 900), (1280, 720)):
        p.set_viewport_size({"width": ancho, "height": alto})
        for modo in ("Solo video", "Solo cancha", "Video y cancha"):
            p.get_by_role("button", name=modo, exact=True).click()
            assert p.evaluate("document.documentElement.scrollHeight") <= alto, (ancho, modo)
            assert p.evaluate("document.querySelector('.mesa .bloque').getBoundingClientRect().bottom") <= alto, (ancho, modo)


def test_dos_teclas_seguidas_guardan_los_dos_tags(abrir):
    """La segunda llega mientras se guarda la primera: antes se perdía sin aviso."""
    p = abrir("analyst")
    _hasta(p, "document.querySelectorAll('.botones button').length > 1")
    p.evaluate("for (const key of ['1', '2']) document.body.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }))")
    _esperar(lambda: len(eventos_repo.get_events("p_t1")) == 2, "se guardan los dos", 5)
    p.locator(".historial li").nth(1).wait_for()


def test_clips_uno_atras_del_otro(abrir):
    for t in (20.0, 60.0):
        eventos_repo.save_event("p_t1", "Presión", t, "home", "analyst")
    p = abrir("viewer")
    _ir(p, "Clips")
    p.get_by_role("button", name="Ver todos seguidos").click()
    video = "document.querySelector('.clips video')"
    p.get_by_text("clip 1 de 2").wait_for()
    _hasta(p, f"{video}.currentTime >= 15 && !{video}.paused")
    p.evaluate(f"{video}.currentTime = 29.5")   # casi al final del primero
    p.get_by_text("clip 2 de 2").wait_for()
    _hasta(p, f"{video}.currentTime >= 55")
    p.evaluate(f"{video}.currentTime = 69.5")
    _hasta(p, f"{video}.paused")      # termina solo


def test_patrones_ver_opinar_y_volver(abrir):
    p = abrir("coach")
    _ir(p, "Patrones")
    p.locator("summary", has_text="Probar otros criterios").click()
    p.locator(".perillas input").nth(0).fill("10")
    p.locator(".perillas input").nth(1).fill("30")
    p.get_by_role("button", name="Probar", exact=True).click()
    momento = p.locator(".probar .momento").first
    momento.locator(".opinion").get_by_role("button", name="Útil").click()
    momento.get_by_text("Guardado").wait_for()
    momento.get_by_label("Comentario").fill("se abre para recibir")
    p.keyboard.press("Enter")
    ver = momento.get_by_role("button", name="en la Mesa táctica").first
    minutos, segundos = ver.locator(".num").inner_text().split(":")
    ver.click()
    _hasta(p, f"Math.abs(document.querySelector('.mesa video').currentTime - {int(minutos) * 60 + int(segundos)}) < 1.1")
    assert p.locator(".botonera").count() == 0   # el cuerpo técnico no taguea
    p.get_by_role("button", name="Volver a Patrones").click()
    assert momento.locator(".opinion").get_by_role("button", name="Útil").get_attribute("aria-pressed") == "true"
    p.reload()
    p.locator("summary", has_text="Lo que opinó").click()
    p.get_by_text("«se abre para recibir»").wait_for()


def test_jugadores_lleva_al_video(abrir):
    p = abrir("viewer")
    _ir(p, "Jugadores")
    p.get_by_role("searchbox").fill("104")
    p.get_by_role("heading", name="Número 104").wait_for()
    p.get_by_role("button", name="Ver en la Mesa táctica").click()
    _hasta(p, "Math.abs(document.querySelector('.mesa video').currentTime - 99.75) < 0.5")
    p.get_by_role("button", name="Volver a Jugadores").click()
    assert p.get_by_role("searchbox").input_value() == "104"   # los filtros quedan


def _calificar_util(numero: int, comentario: str) -> None:
    revision_patrones_repo.guardar("p_t1", {"patron": "desconectado", "track_id": numero, "team": "home", "evidencia_seg": [(10.0 * numero, 99.0)],
                                            "valor_tecnico": 1.0, "severidad": 1.0}, "util", comentario, {}, "coach")


@pytest.fixture
def con_informe(abrir):
    """Un partido con tags, dos momentos útiles y el juego en marcha (corren tan lento que, sin paradas, se estima detenido)."""
    eventos_repo.save_event("p_t1", "Salida", 50, "home")
    for tiempo in ("p_t1", "p_t2"):
        for t in (0.0, 1.0):
            eventos_repo.alternar_parada(tiempo, t)
    _calificar_util(4, "Se abre bien </script>")
    _calificar_util(5, "Nombra a Fulano")
    p = abrir("viewer")
    _ir(p, "Informe")
    p.locator(".jugada").first.wait_for()
    return p


def test_informe(con_informe, tmp_path):
    _partido(20).to_parquet(tmp_path / "suelto_coords_field.parquet")
    _partido(20).to_parquet(tmp_path / "otro_coords_field.parquet")
    p = con_informe
    p.reload()
    p.get_by_role("row", name="Salida 1 0").wait_for()
    p.get_by_text("El 2.º tiempo no tiene tags").wait_for()
    p.get_by_label("Conclusiones del cuerpo técnico").fill("Una conclusión")
    p.get_by_label("El de camiseta más clara").fill("Los Álamos")
    p.locator(".leyenda", has_text="Los Álamos ataca hacia la derecha").wait_for()
    p.get_by_label("Incluir: Lo que se tagueó").uncheck()
    jugadas = p.locator(".jugadas li")
    cuantas = jugadas.count()
    jugadas.first.get_by_role("checkbox").uncheck()
    # Un momento del otro tiempo: lleva a su video y vuelve al informe como estaba.
    boton = p.get_by_role("button", name="del 2.º tiempo en el video").first
    segundo = boton.inner_text().removeprefix("Ver ")
    boton.click()
    p.locator(".ahora", has_text=segundo).wait_for()
    assert p.get_by_role("button", name="2.º tiempo").get_attribute("aria-pressed") == "true"
    p.get_by_role("button", name="Volver a Informe").click()
    p.get_by_role("heading", name="Uno vs Otro").wait_for()
    assert p.get_by_label("Conclusiones del cuerpo técnico").input_value() == "Una conclusión"
    # En papel salen las conclusiones, y no lo que se destildó ni los controles.
    p.emulate_media(media="print")
    assert p.locator(".conclusiones").is_visible() and not p.locator("header.encabezado").is_visible() and not p.locator(".armado").is_visible()
    assert not p.get_by_role("heading", name="Lo que se tagueó").is_visible()
    assert not jugadas.first.is_visible() and jugadas.nth(1).is_visible() and jugadas.count() == cuantas
    p.emulate_media(media="screen")
    # Recargar no pierde lo escrito; cambiar de partido no deja el informe anterior.
    p.reload()
    assert p.get_by_label("Conclusiones del cuerpo técnico").input_value() == "Una conclusión"
    for nombre in ("otro", "suelto"):
        p.get_by_label("Partido", exact=True).select_option(nombre)
        p.get_by_role("heading", name=nombre, exact=True).wait_for()
        assert p.locator(".informe").count() == 1
        assert p.get_by_label("Conclusiones del cuerpo técnico").input_value() == ""


def test_los_graficos_del_informe_se_mueven(con_informe):
    p = con_informe
    jugada = p.locator(".jugada").first
    quieta = jugada.inner_html()
    jugada.click()
    _esperar(lambda: jugada.inner_html() != quieta, "la jugada se mueve")
    p.get_by_role("button", name="Ver minuto a minuto").click()
    p.locator("figcaption", has_text="1.er tiempo, minuto").wait_for()
    p.locator("figcaption", has_text="2.º tiempo, minuto").wait_for()
    # Con el teclado, minuto por minuto.
    p.get_by_label("Minuto del partido").press("Home")
    p.locator("figcaption", has_text="1.er tiempo, minuto 1").wait_for()


def test_los_graficos_se_dibujan_al_verlos_y_una_sola_vez(con_informe):
    p = con_informe
    mapas = p.locator(".mapas")
    assert mapas.get_attribute("data-entra") == "espera"
    mapas.scroll_into_view_if_needed()
    _esperar(lambda: mapas.get_attribute("data-entra") == "ya", "se dibuja al verlo")
    _esperar(lambda: mapas.get_attribute("data-entra") is None, "termina y queda entero")
    _ir(p, "Clips")
    p.get_by_role("heading", name="Qué clips ver").wait_for()
    _ir(p, "Informe")
    mapas.scroll_into_view_if_needed()
    assert mapas.get_attribute("data-entra") is None


def test_los_cambios_de_vista_se_funden(abrir):
    p = abrir("admin", 1024, 500)
    # Cada cambio que empieza anota su tipo y de qué lado llega.
    p.evaluate("""() => { window.cambios = []; new MutationObserver(() => { const r = document.documentElement;
        if (r.dataset.cambio) cambios.push(r.dataset.cambio + ' ' + r.style.getPropertyValue('--sentido')); }).observe(document.documentElement, { attributeFilter: ['data-cambio'] }); }""")
    _ir(p, "Jugadores")
    p.locator(".jugadores-cuerpo").wait_for()
    _hasta(p, "!('cambio' in document.documentElement.dataset)")
    p.evaluate("scrollTo(0, 200)")
    _ir(p, "Clips")   # la barra de vistas está arriba: el clic desliza la página
    p.get_by_role("heading", name="Clips", exact=True).wait_for()
    p.get_by_role("link", name="Mesa táctica").click()
    p.get_by_role("button", name="Solo cancha").click()
    p.locator(".mesa.ver-cancha").wait_for()
    _hasta(p, "!('cambio' in document.documentElement.dataset)")
    assert p.evaluate("cambios") == ["vista 1", "vista -1", "vista -1", "visor 0"]
    # Dos cambios seguidos, sin esperar al primero: vale el último y no queda nada a medias.
    p.evaluate("() => { const [mesa, clips, patrones] = document.querySelectorAll('header nav a'); clips.click(); patrones.click(); }")
    p.get_by_role("heading", name="Momentos para revisar").wait_for()
    _hasta(p, "!('cambio' in document.documentElement.dataset)")
    assert p.locator("header nav [aria-current]").inner_text() == "Patrones"
    # Quien pidió menos movimiento cambia de vista sin animación.
    p.emulate_media(reduced_motion="reduce")
    p.evaluate("cambios.length = 0")
    _ir(p, "Clips")
    p.get_by_role("heading", name="Clips", exact=True).wait_for()
    assert p.evaluate("cambios") == []


def test_volver_a_una_vista_la_deja_donde_estaba(abrir):
    p = abrir("admin", 1024, 500)
    _ir(p, "Patrones")
    p.get_by_role("heading", name="Momentos para revisar").wait_for()
    p.locator("summary", has_text="De dónde salen").click()
    p.evaluate("scrollTo(0, 150)")
    p.evaluate("location.hash = location.hash.replace('patrones', 'semaforo')")
    p.get_by_role("heading", name="Semáforo").wait_for()
    assert p.evaluate("scrollY") == 0
    p.go_back()
    p.get_by_role("heading", name="Momentos para revisar").wait_for()
    assert p.evaluate("scrollY") == 150


def test_el_informe_para_compartir_se_abre_solo(con_informe, tmp_path):
    p = con_informe
    p.get_by_label("Conclusiones del cuerpo técnico").fill("Una conclusión")
    p.locator(".jugadas li", has_text="Fulano").get_by_role("checkbox").uncheck()
    with p.expect_download() as bajada:
        p.get_by_role("button", name="Bajar para compartir").click()
    archivo = tmp_path / "informe.html"
    bajada.value.save_as(archivo)
    assert "Fulano" not in archivo.read_text()   # lo destildado no viaja, ni escondido
    assert 'data-entra="' not in archivo.read_text()   # ningún gráfico queda esperando para dibujarse: sin JavaScript no se vería
    for con_js in (True, False):
        contexto = p.context.browser.new_context(java_script_enabled=con_js, viewport={"width": 390, "height": 800})
        suelto = contexto.new_page()
        pedidos = []
        suelto.on("request", lambda r: pedidos.append(r.url))
        suelto.goto(archivo.as_uri())
        suelto.get_by_text("Una conclusión").wait_for()
        suelto.get_by_text("Se abre bien").wait_for()
        assert suelto.locator(".jugada").count() >= 1 and suelto.locator("input[type=checkbox], textarea").count() == 0
        assert all(u.startswith(("file:", "data:")) for u in pedidos)
        if con_js:
            quieta = suelto.locator(".jugada").first.inner_html()
            suelto.locator(".jugada").first.click()
            _esperar(lambda: suelto.locator(".jugada").first.inner_html() != quieta, "la jugada se mueve")
        contexto.close()


def test_plantel_y_semaforo(abrir, tmp_path):
    p = abrir("admin")
    _ir(p, "Semáforo")
    p.get_by_role("button", name="Plantel", exact=True).click()
    p.get_by_role("button", name="Crear equipo").click()
    p.get_by_label("Nombre").fill("Primera")
    p.get_by_role("button", name="Crear", exact=True).click()
    planilla = tmp_path / "plantel.csv"
    planilla.write_bytes("Apellido;Nombre;Dorsal\r\nPérez;Juan;9\r\nNúñez;Ana;\r\n".encode("windows-1252"))   # como Excel
    p.locator("input[type=file]").set_input_files(planilla)
    p.get_by_text("2 jugadores agregados").wait_for()
    p.get_by_role("rowheader", name="Núñez, Ana").wait_for()
    p.get_by_role("button", name="Planilla del partido").click()
    p.get_by_label("Equipo que jugó").select_option("Primera")
    p.get_by_label("Minutos de Pérez").fill("75")
    p.keyboard.press("Enter")
    p.get_by_text("Minutos de Pérez guardados").wait_for()
    assert p.locator(".luces").count() == 0   # sin función no valora
    dt = abrir("coach")
    _ir(dt, "Semáforo")
    dt.get_by_role("group", name="Valoración de Pérez").get_by_role("button", name="Destacado").click()
    dt.get_by_text("Valoración de Pérez guardada").wait_for()
    fila = next(f for f in semaforo_repo.planilla("Uno vs Otro").values())
    assert (fila["minutos"]["minutos"], fila["dt"]["rating"], fila["dt"]["created_by"]) == (75, "destacado", "coach")
    lector = abrir("viewer")
    _ir(lector, "Semáforo")
    lector.locator(".luz.destacado").wait_for()
    assert lector.locator(".semaforo input, .luces").count() == 0


def test_usuarios_y_contrasena(abrir):
    p = abrir("admin")
    p.locator(".usuario").click()
    p.get_by_role("button", name="Usuarios").click()
    p.get_by_role("button", name="Agregar usuario").click()
    p.get_by_label("Nombre y apellido").fill("Persona Inventada")
    p.get_by_label("Usuario, para ingresar").fill("nueva")
    p.locator("dialog").get_by_label("Contraseña nueva").fill("una-clave-larga")
    p.get_by_label("Repetila").fill("otra")
    p.get_by_role("button", name="Agregar", exact=True).click()
    p.get_by_text("no coinciden").wait_for()
    p.get_by_label("Repetila").fill("una-clave-larga")
    p.get_by_role("button", name="Agregar", exact=True).click()
    p.get_by_role("rowheader", name="Persona Inventada").wait_for()
    v = abrir("viewer")
    v.goto(v.url.split("#")[0] + "#/usuarios/p_t1")   # escribir la dirección no saltea el permiso
    v.locator(".cancha").wait_for()
    assert v.get_by_role("heading", name="Usuarios").count() == 0
    # Se vence la sesión: vuelve al ingreso y lo explica.
    sesion._sesiones.clear()
    _ir(p, "Clips")
    p.get_by_text("La sesión se cerró").wait_for()


def test_cargar_un_partido(abrir, tmp_path, monkeypatch):
    """De elegir el archivo a abrir el partido. Los pasos solo copian archivos: lo que hacen se prueba en test_cargas.py."""
    video, hecho = tmp_path / "IMG_1.mp4", tmp_path / "p_t1_coords_field.parquet"
    v = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 10, (crear_demo.W, crear_demo.H))
    for _ in range(100):
        v.write(crear_demo._fondo())
    v.release()

    def comando(nombre, paso):
        de, a = {"recortar": (procesamiento.VIDEOS / f"{nombre}_original.mp4", procesamiento._recorte(nombre)),
                 "detectar": (hecho, procesamiento._salida(nombre, "coords.parquet")),
                 "calibrar": (procesamiento._puntos(nombre), procesamiento._salida(nombre, "homography.json")),
                 "ubicar": (hecho, procesamiento._salida(nombre, "coords_field.parquet"))}[paso]
        return [sys.executable, "-c", "import shutil, sys; shutil.copy(*sys.argv[1:])", str(de), str(a)]
    monkeypatch.setattr(procesamiento, "VIDEOS", tmp_path / "videos")
    monkeypatch.setattr(procesamiento, "CALIBRACION", tmp_path / "calibracion")
    monkeypatch.setattr(procesamiento, "impedimento", lambda: None)
    monkeypatch.setattr(procesamiento, "_clave_del_detector", lambda: "x")
    monkeypatch.setattr(procesamiento, "_comando", comando)

    p = abrir("coach")   # no gestiona partidos
    p.locator(".usuario").click()
    assert p.get_by_role("button", name="Salir").is_visible() and p.get_by_role("button", name="Cargar un partido").count() == 0
    p = abrir("analyst")
    p.locator(".usuario").click()
    p.get_by_role("button", name="Cargar un partido").click()
    p.get_by_role("button", name="Agregar un video").click()
    p.get_by_label("Video", exact=True).set_input_files(video)
    p.get_by_placeholder("Local vs Visitante").fill("Tercero vs Cuarto")
    p.get_by_label("Nombre del estadio").fill("Prueba")
    p.get_by_label("Largo, en metros").fill("105")
    p.get_by_label("Ancho, en metros").fill("68")
    p.get_by_role("button", name="Subir el video").click()

    # La franja se mueve arrastrando sobre la imagen o con los controles.
    arriba, imagen = p.get_by_label("Borde de arriba"), p.locator("svg.imagen")
    arriba.wait_for()
    caja = imagen.bounding_box()
    p.mouse.move(caja["x"] + 200, caja["y"] + 5)
    p.mouse.down()
    p.mouse.move(caja["x"] + 200, caja["y"] + caja["height"] / 4, steps=3)
    p.mouse.up()
    assert abs(int(arriba.input_value()) - crear_demo.H / 4) <= 2
    arriba.press("Home")
    assert arriba.input_value() == "0"
    p.get_by_role("button", name="Empezar a procesar").click()

    p.get_by_role("article", name="Tercero vs Cuarto").get_by_role("button", name="Marcar la cancha").click()
    referencias, botones = calibrate.puntos_referencia(), p.locator(".esquema button")
    botones.first.wait_for()
    nombres = botones.evaluate_all("(b) => b.map((x) => x.ariaLabel)")
    assert len(set(nombres)) == len(referencias) and not any("_" in n for n in nombres)   # cada punto, con un nombre que se entienda
    guardar = p.get_by_role("button", name="Guardar la cancha")
    for nombre in PUNTOS:
        assert guardar.is_disabled()
        botones.nth(list(referencias).index(nombre)).click()
        caja, (x, y) = imagen.bounding_box(), crear_demo._pixel(*referencias[nombre])[0].tolist()
        p.mouse.click(caja["x"] + x * caja["width"] / crear_demo.W, caja["y"] + y * caja["height"] / crear_demo.H)
        if nombre == PUNTOS[4]:
            p.get_by_text(f"5 de {procesamiento.MIN_PUNTOS} puntos").wait_for()
    p.get_by_text("Calza.").wait_for()
    p.locator(".lupa").press("ArrowRight")
    p.locator(".lupa").press("ArrowRight")
    p.get_by_text("Calza.").wait_for()
    _esperar(guardar.is_enabled, "se probó el último cambio")
    guardar.click()

    abrir_partido = p.get_by_role("button", name="Abrir el partido")
    abrir_partido.wait_for()
    marcados = json.loads((procesamiento.CALIBRACION / "tercero_vs_cuarto_t1_puntos.json").read_text())["puntos"]
    for m in marcados:
        assert np.allclose(m["px"], crear_demo._pixel(*referencias[m["nombre"]])[0], atol=2.5), m
    abrir_partido.click()
    p.locator(".mesa .cancha").wait_for()
    assert p.locator(".partido select").evaluate("(s) => s.selectedOptions[0].text") == "Tercero vs Cuarto"


@pytest.mark.parametrize("ancho, alto", [(1440, 900), (1024, 768), (820, 1180), (390, 844)])
def test_nada_se_sale_de_la_pantalla(abrir, ancho, alto):
    p = abrir("admin", ancho, alto)
    for vista in ("Mesa táctica", "Clips", "Patrones", "Jugadores", "Semáforo", "Informe"):
        _ir(p, vista)
        p.wait_for_load_state("networkidle")
        assert p.evaluate("document.documentElement.scrollWidth") <= ancho, vista
        # Abajo de la vista no queda página vacía.
        assert p.evaluate("""document.documentElement.scrollHeight - Math.max(innerHeight,
            ...[...document.querySelectorAll('main')].map((m) => m.getBoundingClientRect().bottom + scrollY))""") <= 1, vista
        # Las animaciones son de los gráficos: ningún control se deforma al abrir una vista.
        assert p.evaluate("[...document.querySelectorAll('div')].filter((e) => getComputedStyle(e).animationName !== 'none').length") == 0, vista
        # Recortado al borde no suma al ancho de la página: los controles tienen que verse enteros.
        assert p.evaluate("Math.max(...[...document.querySelectorAll('.opciones, .partido, .barra, h1')].map((e) => e.getBoundingClientRect().right))") <= ancho, vista


def test_en_el_celular_tocar_un_campo_no_agranda_la_pagina(abrir, direccion):
    """El iPhone agranda la página al tocar un campo con letra de menos de 16 px."""
    p = abrir("admin").context.browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True).new_page()
    p.goto(direccion)
    p.get_by_role("button", name="Ingresar").wait_for()
    assert p.evaluate("Math.min(...[...document.querySelectorAll('input')].map((e) => parseFloat(getComputedStyle(e).fontSize)))") >= 16


def test_el_invitado_entra_sin_contrasena(direccion, abrir, tmp_path, monkeypatch):
    monkeypatch.setenv("VETA_DEMO", "1")
    usuarios_repo.crear_usuario("invitado", "Invitado", "viewer", CLAVE)
    p = abrir("viewer")
    p.locator(".usuario").click()
    p.get_by_role("button", name="Salir").click()
    p.get_by_role("button", name="Ingresar").wait_for()
    assert p.get_by_role("button", name="Ver la demostración").count() == 0   # hay partidos reales
    for f in tmp_path.glob("p_t*"):
        f.rename(f.with_name(f.name.replace("p_t", "demo_t")))
    p.reload()
    p.get_by_role("button", name="Ver la demostración").click()
    p.locator(".usuario").get_by_text("Invitado").wait_for()
    p.locator(".mesa .cancha").wait_for()


@pytest.mark.parametrize("con_partidos", [True, False])
def test_menu_del_usuario(abrir, con_partidos, tmp_path):
    """Sin partidos quedaba a la izquierda. (El alto en Safari 26.5 no se ve acá: ver el comentario de [popover].)"""
    if not con_partidos:
        for f in tmp_path.glob("*.parquet"):
            f.unlink()
    p = abrir("admin")
    p.locator(".usuario").click()
    boton, menu = p.locator(".usuario").bounding_box(), p.locator("#menu-usuario").bounding_box()
    assert boton["x"] > 1200
    assert menu["x"] > 1100 and menu["x"] + menu["width"] <= 1440
    assert boton["y"] + boton["height"] <= menu["y"] < 70
    assert menu["height"] < 180
