import type { Equipo, Posiciones } from "../api/cliente";
import { profundidad, type Punto } from "./bloque.ts";

export interface EnVideo { x: number; pies: number; alto: number }   // píxeles del video
export interface Marca { track: number; clase: string; equipo: Equipo | null; x: number; y: number; enVideo: EnVideo | null }

/** Índice del cuadro más cercano a `t` (`tiempos` viene ordenado). */
export function cuadroEn(tiempos: number[], t: number): number {
  let a = 0, b = tiempos.length - 1;
  while (a < b) {
    const m = (a + b) >> 1;
    if (tiempos[m]! < t) a = m + 1; else b = m;
  }
  return a > 0 && t - tiempos[a - 1]! <= tiempos[a]! - t ? a - 1 : a;
}

export function marcasDe(p: Posiciones, cuadro: number): Marca[] {
  const marcas: Marca[] = [], v = p.en_video;
  for (let i = p.desde[cuadro] ?? 0; i < (p.desde[cuadro + 1] ?? 0); i++) {
    const g = p.grupos[p.grupo[i]!]!;
    marcas.push({ track: p.track[i]!, clase: g.clase, equipo: g.equipo, x: p.x[i]! / 100, y: p.y[i]! / 100,
      enVideo: v && { x: v.x[i]!, pies: v.pies[i]!, alto: v.alto[i]! } });
  }
  return marcas;
}

const HUECO_MAX = 0.5;   // s: más que esto es una detección perdida, no un cuadro salteado

/** Las marcas en `t`, moviendo a cada track en línea recta entre dos cuadros procesados. Solo para dibujar. */
export function marcasEn(p: Posiciones, t: number): Marca[] {
  if (!p.tiempos.length) return [];
  let i = cuadroEn(p.tiempos, t);
  if (p.tiempos[i]! > t && i > 0) i--;
  const t0 = p.tiempos[i]!, t1 = p.tiempos[i + 1];
  if (t1 === undefined || t <= t0 || t1 - t0 > HUECO_MAX) return marcasDe(p, cuadroEn(p.tiempos, t));
  const k = (t - t0) / (t1 - t0);
  const entre = (a: number, b: number) => a + (b - a) * k;
  const luego = new Map(marcasDe(p, i + 1).map((m) => [m.track, m]));
  return marcasDe(p, i).map((m) => {
    const n = luego.get(m.track);
    if (!n || m.track < 0) return m;
    const a = m.enVideo, b = n.enVideo;
    return { ...m, x: entre(m.x, n.x), y: entre(m.y, n.y), enVideo: a && b && { x: entre(a.x, b.x), pies: entre(a.pies, b.pies), alto: entre(a.alto, b.alto) } };
  });
}

export interface Etiqueta { track: number; x: number; y: number; ancho: number; alto: number }   // x, y: el centro

/** Qué números se escriben sobre el video: los que no pisan a otro número ni a otro jugador.
    Los que ya estaban escritos (`antes`) van primero, para que no aparezcan y desaparezcan a cada cuadro. */
export function numerosQueEntran(etiquetas: Etiqueta[], cuerpos: Etiqueta[], antes: ReadonlySet<number>): Set<number> {
  const pisa = (a: Etiqueta, b: Etiqueta) => a.track !== b.track && Math.abs(a.x - b.x) * 2 < a.ancho + b.ancho && Math.abs(a.y - b.y) * 2 < a.alto + b.alto;
  const puestas: Etiqueta[] = [];
  for (const e of [...etiquetas].sort((a, b) => Number(antes.has(b.track)) - Number(antes.has(a.track)) || b.y - a.y))
    if (!puestas.some((o) => pisa(e, o)) && !cuerpos.some((o) => pisa(e, o))) puestas.push(e);
  return new Set(puestas.map((e) => e.track));
}

/** Los jugadores de campo de un equipo: sin árbitros ni arqueros, que estiran el bloque hasta el arco. */
export function jugadoresDe(marcas: Marca[], equipo: Equipo, arqueros: Set<number>): Punto[] {
  return marcas.filter((m) => m.clase === "player" && m.equipo === equipo && !arqueros.has(m.track)).map((m) => [m.x, m.y] as const);
}

const MUESTRAS = 5;

/** Profundidad típica de cada equipo en `n` tramos iguales del video; null donde no hay datos. */
export function vetaDe(p: Posiciones, n: number): Record<Equipo, (number | null)[]> {
  const arqueros = new Set(p.arqueros), veta = { home: [] as (number | null)[], away: [] as (number | null)[] };
  const paso = p.duracion / n;
  for (let k = 0; k < n; k++) {
    const vistos = new Set<number>();
    for (let j = 0; j < MUESTRAS; j++) {
      const t = (k + (j + 0.5) / MUESTRAS) * paso, c = cuadroEn(p.tiempos, t);
      if (Math.abs((p.tiempos[c] ?? Infinity) - t) <= Math.max(paso, HUECO_MAX)) vistos.add(c);
    }
    const cuadros = [...vistos].map((c) => marcasDe(p, c));
    for (const equipo of ["home", "away"] as const) {
      const v = cuadros.map((m) => profundidad(jugadoresDe(m, equipo, arqueros))).filter((x) => x !== null).sort((a, b) => a - b);
      veta[equipo].push(v.length ? v[v.length >> 1]! : null);
    }
  }
  return veta;
}
