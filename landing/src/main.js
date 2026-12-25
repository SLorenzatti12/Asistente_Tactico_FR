import "@fontsource/chakra-petch/400.css";
import "@fontsource/chakra-petch/600.css";
import "@fontsource-variable/dm-sans";
import "./estilos.css";
import datos from "./datos.json";
import { DESDE, DURA, fondo, lim, mezclar, paso } from "./partido.js";

const $ = (q) => document.querySelector(q), raiz = document.documentElement;
const canvas = $("#escena"), video = $("#fondo"), regla = $(".regla"), secciones = [...document.querySelectorAll("[data-parada]")];
const quieto = matchMedia("(prefers-reduced-motion: reduce)"), PX = 5;   // píxeles por metro en el altímetro
const minuto = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;

// ── El video completo ──
const dialogo = $("#video"), pelicula = dialogo.querySelector("video");
document.querySelectorAll("[data-video]").forEach((b) => b.addEventListener("click", () => { dialogo.showModal(); pelicula.play().catch(() => {}); }));
$("#cerrar").addEventListener("click", () => dialogo.close());
dialogo.addEventListener("click", (e) => { if (e.target === dialogo) dialogo.close(); });
dialogo.addEventListener("close", () => pelicula.pause());
pelicula.addEventListener("error", () => { $("#falta").hidden = false; });

// ── El altímetro ──
for (let m = 160; m >= -250; m -= 5) {
  const i = document.createElement("i"); i.style.top = `${-m * PX}px`; if (m % 20 === 0) i.dataset.m = m; regla.append(i);
}

/** En qué parada está la página. Mientras una sección está pegada no cambia; entre dos, avanza. */
function parada() {
  const y = scrollY;
  for (let i = 0; i < secciones.length - 1; i++) {
    const alto = secciones[i].firstElementChild.offsetHeight, fin = secciones[i].offsetTop + secciones[i].offsetHeight - alto;
    if (y < fin + alto) return i + lim((y - fin) / alto);
  }
  return secciones.length - 1;
}

let s = parada(), t = quieto.matches ? 50 : DESDE, elegido = 6, medido = 2, escena = null, ultimo = 0, dpr = 1, lento = 0, cuadros = 0, anterior = "";

function elegir(i) {
  elegido = (i + datos.tags.length) % datos.tags.length;
  const tag = datos.tags[elegido]; t = quieto.matches ? tag.t : tag.t - 5;
  $("#jugada").textContent = tag.tipo; $("#detalle").textContent = `${tag.local ? "Local" : "Visitante"}, ${minuto(tag.t)}`;
}
$("#anterior").addEventListener("click", () => elegir(elegido - 1));
$("#siguiente").addEventListener("click", () => elegir(elegido + 1));
const enVeta = () => escena && s > 2.6 && s < 3.5, desdeArriba = () => escena && s > .85 && s < 1.15;
canvas.addEventListener("pointermove", (e) => {
  const i = desdeArriba() ? escena.jugadorEn(e.clientX, e.clientY) : -1;
  if (i >= 0) medido = i;
  canvas.style.cursor = i >= 0 || (enVeta() && escena.tagEn(e.clientX, e.clientY) >= 0) ? "pointer" : "";
});
canvas.addEventListener("click", (e) => {
  const i = desdeArriba() ? escena.jugadorEn(e.clientX, e.clientY) : enVeta() ? escena.tagEn(e.clientX, e.clientY, 34) : -1;
  if (i >= 0) { if (enVeta()) elegir(i); else medido = i; }
});

function medir() {
  dpr = Math.min(devicePixelRatio, innerWidth < 900 ? 1.75 : 2);
  // No achica la resolución de una pantalla grande hasta ver si la máquina la aguanta.
  escena?.medir(canvas.clientWidth, canvas.clientHeight, dpr); anterior = "";
}
addEventListener("resize", medir);

function cuadro(ahora) {
  requestAnimationFrame(cuadro);
  const dt = Math.min(.1, (ahora - ultimo) / 1000); ultimo = ahora;
  const va = parada(), enInicio = va < .004;
  s = quieto.matches ? Math.round(va) : Math.abs(va - s) < .0005 ? va : s + (va - s) * (1 - Math.exp(-dt * 9));

  // En el inicio manda el video; al bajar, la escena sigue desde el mismo instante.
  const conVideo = enInicio && s < .01 && !video.error;
  if (conVideo && video.style.opacity === "0" && !quieto.matches) { video.currentTime = 0; t = DESDE; }
  video.style.opacity = conVideo || !escena ? 1 : 0;
  if (!quieto.matches) {
    if (conVideo || !escena) { if (video.paused && !document.hidden) video.play().catch(() => {}); if (!video.paused) t = DESDE + video.currentTime; }
    else {
      if (!video.paused) video.pause();
      t += dt;
      const tag = datos.tags[elegido];
      if (s > 2.6 ? t < tag.t - 5 || t > tag.t + 10 : t > datos.duracion - 1) t = s > 2.6 ? tag.t - 5 : 0;
      if (s < .01 && t > DESDE + DURA) t = DESDE;   // sin el video de fondo, la escena hace el mismo ciclo
    }
  }
  const enCorte = paso(s, 2.4, 2.9) * (1 - paso(s, 3.1, 3.6));
  raiz.style.setProperty("--velo", paso(s, .3, .9) * (1 - paso(s, 11.2, 11.9)) * (innerWidth < 900 ? 1 : 1 - enCorte));
  raiz.style.setProperty("--velo-abajo", innerWidth < 900 ? 0 : enCorte);
  secciones.forEach((q, i) => { q.firstElementChild.style.opacity = 1 - paso(Math.abs(va - i), .1, .42); });   // mientras la cámara viaja no hay texto
  raiz.style.setProperty("--hay-partido", 1 - paso(s, 3.5, 3.9));
  $("#reloj").textContent = minuto(t);
  const lugar = secciones[Math.round(s)].dataset.parada; if ($("#lugar").textContent !== lugar) $("#lugar").textContent = lugar;
  raiz.style.setProperty("--giro", `${mezclar(-24, -8, lim((va - 3.3) / 1.4))}deg`);
  if (!escena) return;

  const firma = quieto.matches ? `${s} ${t} ${elegido} ${medido}` : "";   // sin movimiento, se dibuja solo si algo cambió
  if ((conVideo && !quieto.matches) || (firma && firma === anterior)) { if (conVideo) altimetro(25.3); return; }
  anterior = firma;
  const enQue = quieto.matches && s === 3 ? datos.tags[elegido].t : t;   // quieta, la veta muestra la jugada elegida
  const f = fondo(quieto.matches || t > DESDE + DURA || t < DESDE ? 5 : t - DESDE), sube = paso(s, .04, .35);
  altimetro(escena.cuadro({ s, t: enQue, torresPrendidas: f.torresPrendidas.map((v) => mezclar(v, 1, sube)), marcado: Math.max(f.marcado, sube), elegido, medido, resalte: paso(s, 2.7, 3) }));
  const rotulo = $("#medida"), { metros, x, y } = escena.medida;
  rotulo.style.opacity = paso(s, .93, .99) * (1 - paso(s, 1.01, 1.08));
  if (s > .9 && s < 1.1) { rotulo.textContent = `${metros.toFixed(1).replace(".", ",")} m`; rotulo.style.transform = `translate(${x}px, ${y}px) translate(-50%, -190%)`; }
  if (++cuadros % 12 === 0 || quieto.matches) document.querySelectorAll("[data-medida]").forEach((b) => { const [k, que] = b.dataset.medida.split(","); b.textContent = escena.bloques[k][que].toFixed(1).replace(".", ","); });

  // Si la máquina no llega, baja la resolución antes que los cuadros.
  lento = dt > .024 ? lento + 1 : Math.max(0, lento - 1);
  if (lento > 40 && dpr > .8) { dpr *= .8; lento = 0; escena.medir(canvas.clientWidth, canvas.clientHeight, dpr); }
}
function altimetro(m) { regla.style.transform = `translateY(${m * PX}px)`; $("#altura").textContent = String(Math.round(m)).replace("-", "−"); }

requestAnimationFrame(cuadro);
Promise.all([import("./escena.js"), document.fonts.load("600 58px 'Chakra Petch'")]).then(async ([{ crearEscena }]) => {
  const nueva = crearEscena(canvas, datos, { sombras: innerWidth < 900 ? 0 : 1024 });
  nueva.medir(canvas.clientWidth, canvas.clientHeight, 1);
  for (const lugar of [1, 2, 3, 5, 11, 12, s]) { nueva.cuadro({ s: lugar, t, elegido }); await new Promise(requestAnimationFrame); }   // la placa prepara todo mientras se ve el video
  escena = nueva; medir(); elegir(elegido); t = quieto.matches ? 50 : DESDE; raiz.dataset.escena = "lista";
}).catch((e) => { raiz.dataset.escena = "no"; console.warn("Sin escena 3D:", e.message); });   // queda la página con la imagen del inicio
