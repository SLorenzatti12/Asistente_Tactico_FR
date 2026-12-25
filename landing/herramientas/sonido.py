"""
El sonido del video de 30 segundos, hecho desde cero: no usa grabaciones ni música de nadie.
=============================================================================================
Los golpes van en los mismos segundos que la imagen (`src/pelicula.js`), a 96 pulsos por minuto,
y el pasaje de la veta suena con los datos del partido: cada barra es una nota según su largo.

    python3 herramientas/sonido.py            # junta veta_mudo.mp4 con el sonido → public/veta.mp4
"""
import json
import re
import subprocess
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

RAIZ = Path(__file__).resolve().parents[1]
FS, DURA, P = 48000, 30.0, 0.625   # P: un pulso
AZAR = np.random.default_rng(24)
mezcla = {"musica": np.zeros((int(FS * DURA), 2)), "efectos": np.zeros((int(FS * DURA), 2)), "espacio": np.zeros((int(FS * DURA), 2))}


def tiempo(s: float) -> np.ndarray:
    return np.arange(int(FS * s)) / FS


def filtro(x: np.ndarray, tipo: str, f, orden: int = 2) -> np.ndarray:
    return sosfilt(butter(orden, f, tipo, fs=FS, output="sos"), x)


def caida(t: np.ndarray, sube: float, baja: float) -> np.ndarray:
    return np.minimum(t / sube, 1) * np.exp(-np.maximum(t - sube, 0) / baja)


def poner(x: np.ndarray, en: float, vol: float = 1, pan: float = 0, pista: str = "efectos", eco: float = 0) -> None:
    i = int(en * FS)
    x = x[: len(mezcla[pista]) - i] * vol
    if not len(x):
        return
    lados = np.stack([x * np.cos((pan + 1) * np.pi / 4), x * np.sin((pan + 1) * np.pi / 4)], 1) * np.sqrt(2)
    mezcla[pista][i : i + len(x)] += lados
    if eco:
        mezcla["espacio"][i : i + len(x)] += lados * eco


def nota(m: float) -> float:
    return 440 * 2 ** ((m - 69) / 12)


def ruido(s: float) -> np.ndarray:
    return AZAR.standard_normal(int(FS * s))


# ── Efectos ──
def torre(en: float, pan: float, prende: bool) -> None:
    """El contactor de una torre: un golpe metálico, y el zumbido que queda (o que se corta)."""
    t = tiempo(.7)
    golpe = np.sin(2 * np.pi * (62 if prende else 48) * t * (1 + .5 * np.exp(-t * 60))) * caida(t, .001, .09)
    chapa = sum(np.sin(2 * np.pi * f * t + i) * caida(t, .0005, .05 + .02 * i) for i, f in enumerate((410, 987, 1730, 2630))) * .16
    chispa = filtro(ruido(.7), "highpass", 3000) * caida(t, .0005, .012) * .5
    poner(golpe + chapa + chispa, en, .5, pan, eco=.35)


def viento(en: float, dura: float, desde: float, hasta: float, vol: float, pan0: float = 0, pan1: float = 0) -> None:
    """La cámara que viaja: ruido por bandas, cada vez más agudo o más grave, con el pico a los dos tercios."""
    t, x = tiempo(dura), ruido(dura)
    u = t / dura
    bandas = np.geomspace(desde, hasta, 9)
    total = sum(filtro(x, "bandpass", [f * .8, min(f * 1.25, 20000)]) * np.exp(-((u * 8 - i) / 1.3) ** 2) for i, f in enumerate(bandas))
    total *= np.sin(np.pi * u ** 1.6) ** 1.4
    pan = pan0 + (pan1 - pan0) * u
    i = int(en * FS)
    lados = np.stack([total * np.cos((pan + 1) * np.pi / 4), total * np.sin((pan + 1) * np.pi / 4)], 1) * vol
    mezcla["efectos"][i : i + len(t)] += lados[: len(mezcla["efectos"]) - i]
    mezcla["espacio"][i : i + len(t)] += lados[: len(mezcla["efectos"]) - i] * .3


def tic(en: float, m: float, vol: float, pan: float = 0, baja: float = .07, eco: float = .4) -> None:
    t = tiempo(baja * 7)
    f = nota(m)
    poner((np.sin(2 * np.pi * f * t) + .35 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 40)) * caida(t, .001, baja), en, vol, pan, eco=eco)


def bajon(en: float, desde: float, hasta: float, dura: float, vol: float) -> None:
    t = tiempo(dura)
    f = hasta + (desde - hasta) * np.exp(-t * 7 / dura)
    poner(np.tanh(1.6 * np.sin(2 * np.pi * np.cumsum(f) / FS)) * caida(t, .004, dura / 3.2), en, vol, eco=.12)


# ── Música ──
def cuerda(en: float, dura: float, notas: list[float], vol: float, brillo: float = 900, sube: float = .5) -> None:
    """Un acorde sostenido: sierras apenas desafinadas, a los dos lados."""
    t = tiempo(dura + .8)
    env = np.minimum(t / sube, 1) * np.clip((dura + .8 - t) / .8, 0, 1)
    for lado in (-1, 1):
        x = sum(((nota(m) * (1 + lado * .0016 + d) * t + .37 * k) % 1) * 2 - 1 for k, m in enumerate(notas) for d in (-.0021, .0023))
        poner(filtro(filtro(x / len(notas), "lowpass", brillo, 4), "highpass", 90) * env, en, vol, lado * .75, "musica", eco=.3)


def bajo(en: float, m: float, dura: float, vol: float) -> None:
    t = tiempo(dura)
    f = nota(m)
    x = np.sin(2 * np.pi * f * t) + .45 * filtro(((f * t) % 1) * 2 - 1, "lowpass", 260)
    poner(np.tanh(1.3 * x) * np.minimum(t / .006, 1) * np.clip((dura - t) / .05, 0, 1) * np.exp(-t * 1.6), en, vol, 0, "musica")


def bombo(en: float, vol: float) -> None:
    t = tiempo(.42)
    poner(np.sin(2 * np.pi * (46 * t + 9 * (1 - np.exp(-t * 34)) / 3.4)) * caida(t, .002, .12) + filtro(ruido(.42), "highpass", 2500) * caida(t, .0003, .004) * .25, en, vol, 0, "musica")


def platillo(en: float, vol: float, pan: float) -> None:
    t = tiempo(.09)
    poner(filtro(ruido(.09), "highpass", 7500) * caida(t, .0008, .018), en, vol, pan, "musica")


def palma(en: float, vol: float) -> None:
    t = tiempo(.3)
    poner(filtro(ruido(.3), "bandpass", [900, 3800]) * (caida(t, .001, .05) + .6 * caida(np.maximum(t - .012, 0), .001, .02)), en, vol, 0, "musica", eco=.5)


def arpegio(en: float, m: float, vol: float, pan: float) -> None:
    t = tiempo(.36)
    f = nota(m)
    x = np.sin(2 * np.pi * f * t + 1.7 * np.exp(-t * 16) * np.sin(2 * np.pi * f * 2 * t))
    poner(x * caida(t, .002, .085), en, vol, pan, "musica", eco=.45)


def componer(datos: dict) -> None:
    # 0,0 – La cancha prendida: tribuna de fondo y las cuatro torres.
    t = tiempo(4.6)
    rumor = filtro(filtro(ruido(4.6), "bandpass", [250, 1400]), "lowpass", 900) * (1 + .3 * np.sin(2 * np.pi * .7 * t + 1) + .2 * np.sin(2 * np.pi * 1.9 * t))
    for lado in (-1, 1):
        poner(np.roll(rumor, lado * 900) * np.minimum(t / .8, 1) * np.where(t < 2.5, 1, np.maximum(0, 1 - (t - 2.5) / 1.7) ** 1.5), 0, .11, lado * .8, "musica")
    for i, pan in enumerate((-.7, .7, -.9, .9)):
        torre(.1 + i * P / 2 * .75, pan, True)
        torre(2.5 + [0, .75, 1.5, 2.25][i] * P, pan, False)
        zumbido = tiempo(2.5 + [0, .75, 1.5, 2.25][i] * P - .1 - i * P / 2 * .75)
        poner(filtro(np.sign(np.sin(2 * np.pi * (100 + i * .4) * zumbido)), "bandpass", [180, 900]) * np.minimum(zumbido / .3, 1), .1 + i * P / 2 * .75, .022, pan)
    cuerda(.2, 2.3, [50, 57, 62, 65], .16, 700, 1.0)
    cuerda(2.5, 2.4, [46, 53, 58, 62], .10, 420, .3)

    # 5,0 – A oscuras: la línea recorre la cancha y cada marca suena donde aparece.
    viento(4.55, 2.0, 500, 6500, .16, -.9, .9)
    escala = [62, 65, 67, 69, 72, 74, 77, 79, 81, 84]
    hz, i0 = datos["hz"], int((44 + 5.7) * datos["hz"])
    xs = sorted(sum(j["x"][: i0 + 1]) / 10 - 52.5 for j in datos["gente"])
    for n, x in enumerate(xs):
        u = np.interp(x + 3, [-56, 68], [0, 1])
        tic(5 + 1.4 * np.interp(u, 3 * np.linspace(0, 1, 200) ** 2 - 2 * np.linspace(0, 1, 200) ** 3, np.linspace(0, 1, 200)), escala[n % 10] + (12 if n % 3 == 0 else 0), .085, x / 60)
    cuerda(5, 2.4, [50, 57, 62, 64], .13, 800, .6)

    # 7,5 – La cámara sube, y ahí entra el ritmo.
    viento(6.75, 2.0, 260, 5200, .34)
    for en, m in ((8.75, 86), (8.75 + P, 89)):
        tic(en, m, .16, -.25, .1)
        tic(en + .05, m + 5, .08, .25, .08)
    viento(10.0, 1.4, 3800, 300, .26)
    bajon(11.2, 120, 41, 1.1, .3)
    for k in range(2):
        tic(11.1 + k * .09, 81 + 5 * k, .1, -.4 + .8 * k)

    # 12,5 – Para abajo del pasto; la veta se dibuja con sus propios datos.
    viento(12.2, 1.9, 4200, 130, .4)
    bajon(13.75, 150, 36.7, 1.9, .45)
    largo = np.array(datos["veta"], float)
    pent = np.array([50, 53, 55, 57, 60, 62, 65, 67, 69, 72, 74, 77])
    for n in range(0, 160, 2):
        en = 13.35 + 1.75 * (n / 160 + .07) / 1.14 * 1.0
        for k in (0, 1):
            alto = np.interp(largo[n, k], [largo.min(), largo.max()], [0, len(pent) - 1])
            tic(en + k * .008, pent[int(round(alto))] + (24 if k == 0 else 12), .026, (n / 80 - 1) * .8, .035, .3)
    viento(15.1, 1.15, 900, 5200, .1, -.8, -.15)
    # 16,25 – El clip.
    for d, m, v in ((0, 74, .2), (0, 81, .16), (.07, 86, .14), (.14, 93, .08)):
        tic(16.25 + d, m, v, -.1, .22)
    bajon(17.5, 110, 44, .9, .3)
    # 19,7 – Se abre la interfaz; 22,5 cambia de pantalla.
    viento(19.45, 1.0, 400, 7000, .28)
    tic(20.3, 86, .1, 0, .14)
    viento(22.25, .5, 2500, 700, .16)
    t = tiempo(.08)   # el toque en "Útil"
    poner(filtro(ruido(.08), "bandpass", [1200, 6000]) * caida(t, .0004, .007) + np.sin(2 * np.pi * 190 * t) * caida(t, .001, .02), 23.72, .35, -.45)
    tic(23.76, 81, .1, -.4, .16)
    for n in range(63):   # el comentario, tecla por tecla
        if n % 2 == 0:
            q = tiempo(.05)
            poner(filtro(ruido(.05), "bandpass", [1800 + 500 * AZAR.random(), 5200]) * caida(q, .0004, .005 + .003 * AZAR.random()), 23.95 + 1.05 * n / 63 + .008 * AZAR.random(), .07 + .04 * AZAR.random(), -.3 + .5 * n / 63)
    viento(25.1, .8, 5200, 240, .34)
    # 26,35 – La muesca se hunde y queda el logo.
    bajon(26.4, 160, 36.7, 2.2, .5)
    tic(26.4, 74, .12, 0, .3)

    # La música: re menor, y termina en fa mayor.
    acordes = [(7.5, [50, 57, 60, 65], 38), (10, [46, 53, 58, 62], 34), (12.5, [43, 50, 58, 62], 31), (15, [45, 52, 57, 60], 33),
               (17.5, [50, 57, 60, 65], 38), (20, [46, 53, 58, 65], 34), (22.5, [48, 55, 60, 64], 36)]
    for en, notas, raiz in acordes:
        lleno = en != 12.5
        cuerda(en, 2.5, notas, .2 if lleno else .13, 1500 if en >= 17.5 else 1100, .08)
        for k in range(16):
            momento = en + k * P / 4
            if en == 12.5 and k < 8:
                continue   # la bajada va sin ritmo
            if k in (0, 3, 6, 10, 14):
                bajo(momento, raiz + (12 if k == 14 else 0), P / 4 * (2.4 if k in (0, 6, 10) else 1.3), .2)
            arpegio(momento, notas[(k * 3) % 4] + 12 + (12 if k % 8 > 4 else 0), .09 if k % 4 else .12, .55 * np.sin(k * 1.9))
            if k % 4 == 0:
                bombo(momento, .4)
            if k % 8 == 4:
                palma(momento, .2)
            if k % 2 or en >= 17.5:
                platillo(momento, .05 if k % 4 == 2 else .03, .3 * (-1) ** k)
    cuerda(26.35, 3.1, [41, 53, 57, 60, 64, 69], .3, 2200, .03)
    for k, m in enumerate((65, 72, 76, 81, 84)):
        arpegio(26.9 + k * P / 4, m, .1, -.5 + .25 * k)


def reverberar(x: np.ndarray) -> np.ndarray:
    t = tiempo(2.2)
    sala = np.stack([filtro(AZAR.standard_normal(len(t)), "lowpass", 4500) * np.exp(-t * 3.4) for _ in range(2)], 1)
    n = len(x) + len(t)
    y = np.fft.irfft(np.fft.rfft(x, n, axis=0) * np.fft.rfft(sala, n, axis=0), n, axis=0)[: len(x)]
    return y / np.sqrt((sala ** 2).sum(0).mean())


def main() -> None:
    componer(json.loads((RAIZ / "src/datos.json").read_text()))
    total = mezcla["musica"] + mezcla["efectos"] + .5 * reverberar(mezcla["espacio"])
    total = np.stack([filtro(total[:, k], "highpass", 28) for k in (0, 1)], 1)
    t = np.arange(len(total)) / FS
    total *= np.clip((DURA - t) / .9, 0, 1)[:, None] ** 1.3   # el final se apaga, sin corte
    total = np.tanh(total / np.abs(total).max() * 1.5)
    wav = RAIZ / "public/veta.wav"
    wavfile.write(wav, FS, (total * .8 * 32767).astype(np.int16))
    # Volumen para web: unos −15 LUFS, y un limitador con sobremuestreo para que ningún pico pase de −1 dB ya comprimido.
    medida = subprocess.run(["ffmpeg", "-hide_banner", "-i", wav, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    lufs = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", medida)[-1])
    norma = f"volume={-14.7 - lufs:.2f}dB,aresample=192000,alimiter=limit=0.72:attack=3:release=80:level=false,aresample=48000"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", RAIZ / "herramientas/veta_mudo.mp4", "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", norma,
                    "-c:a", "aac", "-b:a", "192k", "-t", "30", "-metadata", "title=Veta", "-movflags", "+faststart", RAIZ / "public/veta.mp4"], check=True)
    wav.unlink()
    print("public/veta.mp4 listo")


if __name__ == "__main__":
    main()
