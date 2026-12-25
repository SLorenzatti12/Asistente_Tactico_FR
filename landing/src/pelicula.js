// El video de fondo y el video de 30 segundos, cuadro por cuadro. La filma herramientas/filmar.py.
// La música va a 96 pulsos por minuto: un compás son 2,5 s, y cada corte cae en un pulso (P).
import "@fontsource/chakra-petch/600.css";
import "@fontsource-variable/dm-sans";
import datos from "./datos.json";
import { crearEscena } from "./escena.js";
import { apaga, DESDE, fondo, lim, mezclar, paso, prende } from "./partido.js";

const $ = (q) => document.querySelector(q), P = .625, ANCHO = 1920, ALTO = 1080;
const llega = (v, a, b) => 1 - (1 - lim((v - a) / (b - a))) ** 4;
const viaja = (v, a, b) => { const t = lim((v - a) / (b - a)); return t ** 3 * (t * (t * 6 - 15) + 10); };
const lista = (nombre, n) => Promise.all(Array.from({ length: n }, (_, i) => { const m = new Image(); m.src = `herramientas/interfaz/${nombre}_${String(i).padStart(3, "0")}.jpg`; return m.decode().then(() => m); }));

await Promise.all([document.fonts.load("600 58px 'Chakra Petch'"), document.fonts.load("700 58px 'DM Sans Variable'")]);
const e = crearEscena($("canvas"), datos, { sombras: 2048, conservar: true });
e.medir(ANCHO, ALTO, 1);
const [mesa, patrones] = await Promise.all([lista("mesa", 75), lista("patrones", 65)]);

// Cámara: [segundo, elevación, distancia, mira x, y, z, corrida x, y]
const CLIP = 94, xClip = (e.X(CLIP - 5) + e.X(CLIP + 10)) / 2;
const CAMARA = [
  [0, 6.5, 66, 0, 4, 0, 0, .2], [4.6, 13, 102, 0, 1, 0, 0, .2], [6.7, 13.5, 104, 0, 1, 0, 0, .2],
  [8.6, 89.9, 204, 0, 0, 0, 0, .085], [10, 89.9, 196, 0, 0, 0, 0, .085],
  [11.25, 31, 118, -2, 0, 0, 0, .1], [12.3, 29, 114, -2, 0, 0, 0, .1],
  [13.9, 13.5, 168, 0, -3, 38, 0, 0], [17.49, 13.5, 160, -2, -3.5, 38, 0, 0],
  [17.5, 8, 66, xClip - 3, -21.5, e.FRENTE, 0, 0], [20.4, 6, 54, xClip, -21.5, e.FRENTE, 0, 0],
];
function camara(T) {
  const i = Math.max(0, CAMARA.findLastIndex((k) => k[0] <= T)), a = CAMARA[i], b = CAMARA[i + 1];
  if (!b) return [...a.slice(1), 0, 0, 0];
  const u = b[0] - a[0] > 2 || Math.abs(b[2] - a[2]) < 10 ? lim((T - a[0]) / (b[0] - a[0])) : viaja(T, a[0], b[0]);
  return [...a.slice(1).map((v, k) => mezclar(v, b[k + 1], u)), 0, 0, 0];
}

const FRASES = [
  [.75, 2.4, "El partido quedó filmado."], [2.8, 4.8, "Y ahí quedó."], [5.3, 7.2, "Veta lo vuelve a abrir."],
  [8.1, 12.2, "Cada jugador, en metros."], [13.75, 17.35, "Cada jugada, en su minuto."], [17.6, 19.7, "Y el clip, a un toque."],
  [22.6, 25.2, "La última palabra, del cuerpo técnico."],
];
const poner = (q, estilos) => Object.assign($(q).style, estilos);
const ver = (q, op) => poner(q, { opacity: op, visibility: op > .003 ? "visible" : "hidden" });

function pelicula(T) {
  // Las palabras: entran enfocándose y se van rápido.
  const f = FRASES.find(([a, b]) => T >= a && T < b + .2);
  if (f) {
    const entra = llega(T, f[0], f[0] + .4), sale = paso(T, f[1], f[1] + .16);
    $("#frase").textContent = f[2];
    poner("#frase", { opacity: Math.min(entra * 1.5, 1) * (1 - sale), filter: `blur(${(1 - entra) * 12 + sale * 5}px)`, transform: `translateY(calc(-50% + ${(1 - entra) * 22 - sale * 12}px))` });
  }
  ver("#frase", f ? +$("#frase").style.opacity : 0);

  // La escena.
  const cierre = T >= 25.2;
  const s = cierre ? 12 : viaja(T, 6.7, 8.6) + viaja(T, 10, 11.25) + viaja(T, 12.3, 13.9);
  const luz = [0, 1, 2, 3].map((i) => (T < 5 ? prende(T - .1 - i * P / 2 * .75) * apaga(T - 2.5 - [0, .75, 1.5, 2.25][i] * P) : paso(T, 7.1, 8.4)));
  const hayBarrido = T > 4.9 && T < 6.6, medidos = [[8.75, 2], [8.75 + P, 7]].findLast(([a]) => T >= a);
  const t = T < 16.25 ? DESDE + Math.min(T, 13.9) + (T > 13.9 ? (T - 13.9) * .4 : 0) : CLIP - 5 + (T - 16.25);
  const params = {
    s, t, torresPrendidas: luz, marcado: T > 4.9 ? 1 : 0, barrido: hayBarrido ? mezclar(-56, 68, paso(T, 5, 6.4)) : null,
    medido: medidos && T < 10 ? medidos[1] : -1, veta: lim((T - 13.35) / 1.75), agujaEn: T < 16.25 ? viaja(T, 15.1, 16.2) * (CLIP - 5) : CLIP - 5 + (T - 16.25),
    elegido: 6, resalte: paso(T, 16.22, 16.3), apagado: T > 17.4 ? .5 : .35, muesca: cierre ? rebota(lim((T - 26.35) / .55)) : 1, estratosCierre: paso(T, 26.3, 27.2),
    camaraFija: cierre ? [0, 108, 0, -238, 0 + e.FRENTE, 0, -.2, 0, 0, 0] : camara(T),
  };
  const conInterfaz = T >= 19.69 && T < 25.95;
  if (!(T > 20.35 && T < 25.2)) e.cuadro(params);

  // Las cifras.
  const m = medidos && T > 8.75 && T < 10 ? paso(T, medidos[0], medidos[0] + .06) : 0;
  ver("#metros", m); if (m) { $("#metros").textContent = `${coma(e.medida.metros)} m`; poner("#metros", { transform: `translate(${e.medida.x}px, ${e.medida.y}px) translate(-50%, -165%)` }); }
  const c = e.bloques[0], cot = paso(T, 11.05, 11.25) * (1 - paso(T, 12.3, 12.5));
  ver("#largo", cot); ver("#ancho", cot);
  if (cot) {
    const [x1, y1] = e.enPantalla((c.x0 + c.x1) / 2, 0, c.z1 + 3.5), [x2, y2] = e.enPantalla(c.x0 - 3.5, 0, (c.z0 + c.z1) / 2);
    $("#largo").textContent = `${coma(c.largo)} m`; $("#ancho").textContent = `${coma(c.ancho)} m`;
    poner("#largo", { transform: `translate(${x1}px, ${y1}px) translate(-50%, -50%)` }); poner("#ancho", { transform: `translate(${x2}px, ${y2}px) translate(-50%, -50%)` });
  }

  // La interfaz real: el clip elegido se abre hasta ocupar la pantalla, y al final se cierra en la línea del logo.
  poner("#interfaz", { visibility: conInterfaz ? "visible" : "hidden" }); ver("#marco", 0); ver("#velo", 0); ver("#toque", 0);
  if (conInterfaz) {
    const abre = viaja(T, 19.69, 20.3), cierra = viaja(T, 25.3, 25.72), [ax, ay] = e.enPantalla(e.X(CLIP - 5) - .4, -13.5, e.FRENTE), [bx, by] = e.enPantalla(e.X(CLIP + 10) + .3, -40.5, e.FRENTE);
    const linea = yLinea, caja = [mezclar(mezclar(ax, 0, abre), 0, cierra), mezclar(mezclar(ay, 0, abre), linea - 4, cierra), mezclar(mezclar(bx, ANCHO, abre), ANCHO, cierra), mezclar(mezclar(by, ALTO, abre), linea + 4, cierra)];
    poner("#interfaz", { clipPath: `inset(${caja[1]}px ${ANCHO - caja[2]}px ${ALTO - caja[3]}px ${caja[0]}px)` });
    ver("#marco", abre < 1 ? 1 : paso(T, 25.3, 25.4) * (1 - paso(T, 25.85, 25.95))); poner("#marco", { left: `${caja[0]}px`, top: `${caja[1]}px`, width: `${caja[2] - caja[0]}px`, height: `${caja[3] - caja[1]}px` });
    const img = $("#interfaz img"); let z, px, py;   // z: aumento; (px, py): qué punto de la captura (en 1440 × 810) queda en el centro
    if (T < 22.5) {
      img.src = mesa[Math.min(74, Math.floor((T - 19.69) * 25))].src;
      const u = viaja(T, 20.9, 22.5); z = mezclar(1, 1.5, u); px = mezclar(720, 520, u); py = mezclar(405, 330, u);
    } else {
      const letras = Math.floor(lim((T - 23.95) / 1.05) * 63);
      img.src = patrones[T < 23.75 ? 0 : 1 + letras].src;
      const u = viaja(T, 22.75, 23.7); z = mezclar(1.12, 2.05, u); px = mezclar(720, 1050, u); py = mezclar(380, 590, u);
      ver("#velo", 1 - cierra);
      const g = lim((T - 23.72) / .4); if (T > 23.72 && g < 1) { ver("#toque", 1 - g); poner("#toque", { left: `${enX(767)}px`, top: `${enY(653)}px`, transform: `scale(${.4 + g * 1.1})` }); }
    }
    const k = z * ANCHO / 1440; img.style.transform = `translate(${ANCHO / 2 - px * k}px, ${ALTO / 2 - py * k}px) scale(${z})`;
    function enX(x) { return ANCHO / 2 + (x - px) * z * ANCHO / 1440; } function enY(y) { return ALTO / 2 + (y - py) * z * ANCHO / 1440; }
  }

  // El logo.
  const a = llega(T, 26.85, 27.4), b = llega(T, 27.4, 27.9);
  ver("#marca", a); poner("#marca", { transform: `translateY(${(1 - a) * 46}px)`, filter: `blur(${(1 - a) * 10}px)` }); ver("#lema", b); poner("#lema", { transform: `translateY(${(1 - b) * 18}px)` });
}
const coma = (v) => v.toFixed(1).replace(".", ",");
const rebota = (u) => { const v = u - 1; return u <= 0 ? 0 : 1 + 2.3 * v ** 3 + 1.3 * v ** 2; };
e.cuadro({ s: 12, t: 0, camaraFija: [0, 108, 0, -238, e.FRENTE, 0, -.2, 0, 0, 0] });
const yLinea = e.enPantalla(0, -238, e.FRENTE)[1];

const DURACION = { fondo: 12, veta: 30 };
window.pintar = async (que, T) => {
  if (que === "fondo") {
    document.querySelectorAll("#cuadro > :not(canvas)").forEach((q) => { q.style.visibility = "hidden"; });
    e.cuadro({ s: 0, t: DESDE + T, ...fondo(T) });
  } else { pelicula(T); const img = $("#interfaz img"); if (img.src) await img.decode(); }
};
window.duracion = DURACION; window.listo = true;
