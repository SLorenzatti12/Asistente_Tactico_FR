import { useEffect, useMemo, useRef, useState } from "react";
import type { Equipo, Posiciones } from "../api/cliente";
import { medirBloque } from "../lib/bloque";
import { numero } from "../lib/formato";
import { jugadoresDe, marcasEn } from "../lib/posiciones";
import type { Reloj } from "../lib/reloj";
import { useCuadros } from "./useReloj";

const MARGEN = 2;   // m alrededor de la cancha
const FRANJAS = 10;

export type Medidas = Record<
  "largo" | "ancho" | "area_grande_largo" | "area_grande_ancho" | "area_chica_largo" | "area_chica_ancho" | "radio_circulo" | "distancia_penal", number>;

type Colores = Record<"home" | "away" | "otro" | "pasto" | "pasto2" | "tiza" | "fondo" | "acento", string>;

export function coloresDe(el: Element): Colores {
  const e = getComputedStyle(el), c = (n: string) => e.getPropertyValue(n).trim();
  return { home: c("--local"), away: c("--visitante"), otro: c("--apagado"), pasto: c("--pasto"), pasto2: c("--pasto-2"), tiza: c("--tiza"), fondo: c("--pizarra-0"), acento: c("--acento") };
}

export const proporcionCancha = (m: Medidas) => (m.largo + 2 * MARGEN) / (m.ancho + 2 * MARGEN);

/** Césped y marcas, en metros (el contexto ya viene escalado). */
export function dibujarCancha(g: CanvasRenderingContext2D, m: Medidas, c: Colores): void {
  const { largo: L, ancho: W, radio_circulo: r, distancia_penal: penal } = m;
  g.fillStyle = c.pasto;
  g.fillRect(-MARGEN, -MARGEN, L + 2 * MARGEN, W + 2 * MARGEN);
  g.fillStyle = c.pasto2;
  for (let i = 0; i < FRANJAS; i += 2) g.fillRect((i * L) / FRANJAS, 0, L / FRANJAS, W);
  g.strokeStyle = g.fillStyle = c.otro;   // más apagadas que el local, que es blanco
  g.globalAlpha = 0.65;
  g.lineWidth = 0.22;
  const arco = (x: number, y: number, radio: number, a = 0, b = 2 * Math.PI) => { g.beginPath(); g.arc(x, y, radio, a, b); g.stroke(); };
  const punto = (x: number) => { g.beginPath(); g.arc(x, W / 2, 0.35, 0, 7); g.fill(); };
  g.strokeRect(0, 0, L, W);
  g.beginPath(); g.moveTo(L / 2, 0); g.lineTo(L / 2, W); g.stroke();
  arco(L / 2, W / 2, r);
  punto(L / 2);
  const theta = Math.acos(Math.max(-1, Math.min(1, (m.area_grande_largo - penal) / r)));
  for (const [x, s] of [[0, 1], [L, -1]] as const) {
    g.strokeRect(x, (W - m.area_grande_ancho) / 2, s * m.area_grande_largo, m.area_grande_ancho);
    g.strokeRect(x, (W - m.area_chica_ancho) / 2, s * m.area_chica_largo, m.area_chica_ancho);
    punto(x + s * penal);
    const eje = s === 1 ? 0 : Math.PI;
    arco(x + s * penal, W / 2, r, eje - theta, eje + theta);
  }
  for (const [x, y, a] of [[0, 0, 0], [L, 0, 0.5], [L, W, 1], [0, W, 1.5]] as const) arco(x, y, 1, a * Math.PI, (a + 0.5) * Math.PI);
  g.globalAlpha = 1;
}

/** Ajusta el lienzo a su tamaño en pantalla y devuelve px por metro. */
export function prepararLienzo(lienzo: HTMLCanvasElement, m: Medidas): { g: CanvasRenderingContext2D; px: number } | null {
  const dpr = window.devicePixelRatio || 1, ancho = lienzo.clientWidth, g = lienzo.getContext("2d");
  if (!g || !ancho) return null;
  const px = ancho / (m.largo + 2 * MARGEN), alto = px * (m.ancho + 2 * MARGEN);
  const w = Math.round(ancho * dpr), h = Math.round(alto * dpr);
  if (lienzo.width !== w || lienzo.height !== h) { lienzo.width = w; lienzo.height = h; }
  g.setTransform(px * dpr, 0, 0, px * dpr, MARGEN * px * dpr, MARGEN * px * dpr);
  return { g, px };
}

/** Cancha vista desde arriba, animada por su cuenta: React no vuelve a dibujar mientras corre el video. */
export function Cancha({ posiciones, reloj }: { posiciones: Posiciones; reloj: Reloj }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [, setAncho] = useState(0);
  const medidas = posiciones.medidas as Medidas;
  const arqueros = useMemo(() => new Set(posiciones.arqueros), [posiciones]);

  useEffect(() => {
    const o = new ResizeObserver(([e]) => setAncho(e!.contentRect.width));
    o.observe(ref.current!);
    return () => o.disconnect();
  }, []);

  useCuadros(reloj, (t) => {
    const lienzo = ref.current, listo = lienzo && prepararLienzo(lienzo, medidas);
    if (!listo) return;
    const { g, px } = listo, c = coloresDe(lienzo), marcas = marcasEn(posiciones, t);
    dibujarCancha(g, medidas, c);
    for (const equipo of ["home", "away"] as const) {
      const b = medirBloque(jugadoresDe(marcas, equipo, arqueros));
      if (!b || b.contorno.length < 3) continue;
      g.beginPath();
      b.contorno.forEach(([x, y]) => g.lineTo(x, y));
      g.closePath();
      g.fillStyle = g.strokeStyle = c[equipo];
      g.globalAlpha = 0.16; g.fill();
      g.globalAlpha = 0.7; g.lineWidth = 1 / px; g.stroke();
      const [x, y] = b.centro, d = 5 / px;
      g.globalAlpha = 1; g.lineWidth = 2 / px;
      g.beginPath(); g.moveTo(x - d, y); g.lineTo(x + d, y); g.moveTo(x, y - d); g.lineTo(x, y + d); g.stroke();
    }
    const r = Math.max(5, Math.min(8, px * 1.1)) / px;
    g.textAlign = "center";
    g.font = `600 ${11 / px}px "Chakra Petch", sans-serif`;
    for (const m of marcas) {
      if (m.clase !== "player" && m.clase !== "goalkeeper") continue;
      const color = m.equipo ? c[m.equipo] : c.otro, arquero = m.clase === "goalkeeper" || arqueros.has(m.track);
      g.beginPath();
      if (m.equipo === "away") g.roundRect(m.x - r * 0.9, m.y - r * 0.9, r * 1.8, r * 1.8, r * 0.3);
      else g.arc(m.x, m.y, r, 0, 2 * Math.PI);
      g.lineWidth = 2 / px;
      g.fillStyle = arquero ? c.pasto : color;   // el arquero va hueco: no cuenta para el bloque
      g.strokeStyle = arquero ? color : c.fondo;
      g.fill(); g.stroke();
      g.lineWidth = 3 / px; g.strokeStyle = c.pasto; g.fillStyle = c.tiza;
      g.strokeText(String(m.track), m.x, m.y - r * 1.5);
      g.fillText(String(m.track), m.x, m.y - r * 1.5);
    }
    for (const m of marcas) {
      if (m.clase !== "ball") continue;
      g.beginPath(); g.arc(m.x, m.y, 4 / px, 0, 7);
      g.fillStyle = "#fff"; g.strokeStyle = "#000"; g.lineWidth = 1.5 / px; g.fill(); g.stroke();
    }
  });

  return <canvas ref={ref} className="cancha" role="img"
                 aria-label="Cancha vista desde arriba, con la posición de cada jugador en este momento. Las medidas de cada bloque están en la tabla." />;
}

const FILAS = [
  ["Amplitud", "de banda a banda", "amplitud", 1, "m"],
  ["Profundidad", "de arco a arco; es el espesor de la veta", "profundidad", 1, "m"],
  ["Área ocupada", "la zona pintada en la cancha", "area", 0, "m²"],
  ["Compacidad", "distancia al centro; menos es más junto", "dispersion", 1, "m"],
] as const;

/** Los `role` están porque a lo ancho se acuesta con una grilla (estilos.css), y ahí deja de anunciarse como tabla. */
export function TablaBloque({ bloques }: { bloques: Record<Equipo, ReturnType<typeof medirBloque>> }) {
  const celda = (e: Equipo, k: (typeof FILAS)[number][2], d: 0 | 1, u: string) => {
    const b = bloques[e];
    return <td role="cell" className="num">{b ? <>{numero(b[k], d)} <small>{u}</small></> : "–"}</td>;
  };
  return (
    <table role="table" className="bloque">
      <caption>El bloque en este momento</caption>
      <thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col"><span className="oculto">Medida</span></th><th role="columnheader" scope="col" className="de-local">Local</th><th role="columnheader" scope="col" className="de-visitante">Visitante</th></tr></thead>
      <tbody role="rowgroup">
        {FILAS.map(([titulo, ayuda, k, d, u]) => (
          <tr role="row" key={k}><th role="rowheader" scope="row">{titulo}<small>{ayuda}</small></th>{celda("home", k, d, u)}{celda("away", k, d, u)}</tr>
        ))}
        <tr role="row"><th role="rowheader" scope="row">Jugadores<small>medidos en este momento</small></th><td role="cell" className="num">{bloques.home?.n ?? "–"}</td><td role="cell" className="num">{bloques.away?.n ?? "–"}</td></tr>
      </tbody>
    </table>
  );
}
