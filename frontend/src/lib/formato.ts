import type { Equipo } from "../api/cliente";

export const EQUIPOS: Record<Equipo, string> = { home: "Local", away: "Visitante" };
export const TIEMPOS = { 1: "1.er tiempo", 2: "2.º tiempo" } as const;

export function mmss(s: number): string {
  const t = Math.max(0, Math.floor(s));
  return `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`;
}

const nf = [0, 1, 2].map((d) => new Intl.NumberFormat("es-AR", { minimumFractionDigits: d, maximumFractionDigits: d }));
export const numero = (x: number, decimales: 0 | 1 | 2 = 0) => nf[decimales]!.format(x);

/** "2026-12-22T19:05:10" → "22/12 19:05" */
export const fecha = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)} ${iso.slice(11, 16)}`;
export const kmh = (ms: number | null) => (ms === null ? "–" : numero(ms * 3.6, 1));
export const cuantos = (n: number, uno: string, varios: string) => `${numero(n)} ${n === 1 ? uno : varios}`;

/** Las señales que busca el análisis, dichas para el cuerpo técnico. */
const PATRONES: Record<string, string> = { desconectado: "Más despegado de su línea que sus compañeros", no_achica: "Se queda atrás cuando su línea sube" };
export const nombrePatron = (patron: string) => PATRONES[patron] ?? patron;
