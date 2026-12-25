// Todo lo que en la escena parece una imagen se dibuja acá: no hay archivos que bajar.
import * as THREE from "three";

export const L = 105, A = 68, TIZA = "#f2f5f7", NARANJA = "#ff8a3d", CIAN = "#00e5ff";

function lienzo(w, h) {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  return [c, c.getContext("2d")];
}
const textura = (c, color = true) => {
  const t = new THREE.CanvasTexture(c);
  if (color) t.colorSpace = THREE.SRGBColorSpace;
  return t;
};

/** Las líneas de la cancha, con (0, 0) en el córner y `e` píxeles por metro. */
function lineas(g, e) {
  const caja = (x, y, w, h) => g.strokeRect(x * e, y * e, w * e, h * e);
  const arco = (x, a, b) => { g.beginPath(); g.arc(x * e, A / 2 * e, 9.15 * e, a, b); g.stroke(); };
  caja(0, 0, L, A);
  g.beginPath(); g.moveTo(L / 2 * e, 0); g.lineTo(L / 2 * e, A * e); g.stroke();
  arco(L / 2, 0, 7);
  const m = Math.acos(5.5 / 9.15);
  for (const lado of [0, 1]) {
    caja(lado ? L - 16.5 : 0, A / 2 - 20.16, 16.5, 40.32);
    caja(lado ? L - 5.5 : 0, A / 2 - 9.16, 5.5, 18.32);
    if (lado) arco(L - 11, Math.PI - m, Math.PI + m); else arco(11, -m, m);
  }
}

export function pasto(margenX, margenY) {
  const e = 18, [c, g] = lienzo((L + margenX * 2) * e, (A + margenY * 2) * e);
  g.fillStyle = "#1d3a31"; g.fillRect(0, 0, c.width, c.height);
  g.save(); g.translate(margenX * e, margenY * e); g.fillStyle = "#234438";
  for (let i = 0; i < 14; i += 2) g.fillRect(L * i / 14 * e, 0, L / 14 * e, A * e);
  g.restore();
  const d = g.getImageData(0, 0, c.width, c.height);
  let s = 7;
  for (let i = 0; i < d.data.length; i += 4) {   // el grano del pasto
    s = (s * 16807) % 2147483647;
    const r = ((s & 255) - 128) * 0.11;
    d.data[i] += r; d.data[i + 1] += r; d.data[i + 2] += r;
  }
  g.putImageData(d, 0, 0);
  for (const [x0, y0, x1, y1] of [[0, 0, margenX * e, 0], [c.width, 0, c.width - margenX * e, 0], [0, 0, 0, margenY * e], [0, c.height, 0, c.height - margenY * e]]) {
    const q = g.createLinearGradient(x0, y0, x1, y1);   // el borde se vuelve transparente
    q.addColorStop(0, "#000"); q.addColorStop(.3, "rgba(0,0,0,.88)"); q.addColorStop(1, "rgba(0,0,0,0)");
    g.globalCompositeOperation = "destination-out"; g.fillStyle = q; g.fillRect(0, 0, c.width, c.height);
  }
  g.globalCompositeOperation = "source-over";
  g.translate(margenX * e, margenY * e); g.strokeStyle = "#dfe8e4"; g.lineWidth = .16 * e;
  lineas(g, e);
  return textura(c);
}

export function halo() {
  const [c, g] = lienzo(256, 256), r = g.createRadialGradient(128, 128, 0, 128, 128, 128);
  for (const [a, color] of [[0, "rgba(255,255,255,1)"], [.08, "rgba(230,245,255,.75)"], [.3, "rgba(170,215,235,.16)"], [1, "rgba(120,190,220,0)"]]) r.addColorStop(a, color);
  g.fillStyle = r; g.fillRect(0, 0, 256, 256);
  return textura(c, false);
}

export function numero(n) {
  const [c, g] = lienzo(128, 80);
  g.font = "600 58px 'Chakra Petch', sans-serif"; g.textAlign = "center"; g.textBaseline = "middle";
  g.lineWidth = 10; g.strokeStyle = "#0a0b0d"; g.strokeText(n, 64, 42);
  g.fillStyle = TIZA; g.fillText(n, 64, 42);
  return textura(c);
}

/** El testigo: cada paso del proceso, dibujado con lo que produce ese paso en este mismo partido. */
export function capas(datos) {
  const W = 2048, H = 448;
  const base = (dibujar) => {
    const [c, g] = lienzo(W, H);
    g.fillStyle = "#101316"; g.fillRect(0, 0, W, H);
    g.lineJoin = "round"; dibujar(g);
    const t = textura(c); t.wrapS = THREE.RepeatWrapping; t.anisotropy = 8;
    return t;
  };
  const color = (j) => (j.local ? TIZA : NARANJA);
  const mosaico = (g, cada) => { for (let k = 0; k < 4; k++) { g.save(); g.translate(k * 512, 0); g.beginPath(); g.rect(0, 0, 512, H); g.clip(); cada(k); g.restore(); } };
  const en = (j, i) => [j.x[i] / L * 470 + 21, j.y[i] / A * 304 + 72];
  const cancha = (g) => { g.save(); g.translate(21, 72); g.strokeStyle = "rgba(138,145,153,.55)"; g.lineWidth = 2; lineas(g, 470 / L); g.restore(); };
  return [
    // El video: la imagen, en píxeles gruesos.
    base((g) => mosaico(g, (k) => {
      for (let y = 0; y < H; y += 32) for (let x = 0; x < 512; x += 32) {
        const v = (Math.sin(x * 12.9 + y * 78.2 + k) * 43758.5) % 1;
        g.fillStyle = `hsl(158 ${26 + v * 8}% ${15 + (Math.floor(x / 64) % 2) * 3 + Math.abs(v) * 5}%)`; g.fillRect(x, y, 32, 32);
      }
      for (const j of datos.gente) { const [x, y] = en(j, 40 + k * 60); g.fillStyle = j.local ? "#e6ecef" : "#2b50a0"; g.fillRect(Math.round(x / 16) * 16, Math.round(y / 16) * 16, 16, 32); }
    })),
    // La detección: una caja por persona.
    base((g) => mosaico(g, (k) => { g.lineWidth = 4; for (const j of datos.gente) { const [x, y] = en(j, 40 + k * 60); g.strokeStyle = TIZA; g.strokeRect(x - 11, y - 30, 22, 44); } })),
    // El seguimiento: por dónde anduvo cada uno en 25 segundos.
    base((g) => mosaico(g, (k) => { g.lineWidth = 3.5; for (const j of datos.gente) { g.strokeStyle = color(j); g.globalAlpha = .9; g.beginPath(); for (let i = 0; i < 100; i++) g.lineTo(...en(j, k * 200 + i)); g.stroke(); } })),
    // La homografía: la cancha medida, cada cinco metros.
    base((g) => mosaico(g, () => {
      g.strokeStyle = "rgba(138,145,153,.4)"; g.lineWidth = 1.5; const e = 470 / L;
      for (let x = 0; x <= L; x += 5) { g.beginPath(); g.moveTo(21 + x * e, 72); g.lineTo(21 + x * e, 72 + A * e); g.stroke(); }
      for (let y = 0; y <= A; y += 5) { g.beginPath(); g.moveTo(21, 72 + y * e); g.lineTo(21 + L * e, 72 + y * e); g.stroke(); }
      g.save(); g.translate(21, 72); g.strokeStyle = TIZA; g.lineWidth = 4; lineas(g, e); g.restore();
    })),
    // El análisis: los dos bloques.
    base((g) => mosaico(g, (k) => {
      cancha(g);
      for (const local of [true, false]) {
        const h = envolvente(datos.gente.filter((j) => j.local === local && !j.arquero).map((j) => en(j, 40 + k * 60)));
        g.beginPath(); h.forEach((p) => g.lineTo(...p)); g.closePath(); g.strokeStyle = g.fillStyle = local ? TIZA : NARANJA; g.lineWidth = 4; g.globalAlpha = .22; g.fill(); g.globalAlpha = 1; g.stroke();
      }
    })),
    // La interfaz: la barra de tiempo, con un clip elegido.
    base((g) => {
      const n = datos.veta.length;
      datos.veta.forEach(([a, b], i) => {
        const x = i / n * W, elegido = i > 48 && i < 60;
        g.fillStyle = elegido ? CIAN : TIZA; g.fillRect(x, H / 2 - 6 - a * 3.2, W / n * .5, a * 3.2);
        g.fillStyle = elegido ? CIAN : NARANJA; g.fillRect(x, H / 2 + 6, W / n * .5, b * 3.2);
      });
    }),
  ];
}

/** El menor polígono que encierra los puntos (el bloque, igual que en el sistema). */
export function envolvente(puntos) {
  const orden = [...puntos].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const giro = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const media = (lista) => {
    const h = [];
    for (const p of lista) { while (h.length > 1 && giro(h.at(-2), h.at(-1), p) <= 0) h.pop(); h.push(p); }
    h.pop();
    return h;
  };
  return [...media(orden), ...media([...orden].reverse())];
}
