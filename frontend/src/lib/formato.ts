import type { Equipo } from "../api/cliente";

export const EQUIPOS: Record<Equipo, string> = { home: "Local", away: "Visitante" };

export function mmss(s: number): string {
  const t = Math.max(0, Math.floor(s));
  return `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`;
}

const nf = [0, 1, 2].map((d) => new Intl.NumberFormat("es-AR", { minimumFractionDigits: d, maximumFractionDigits: d }));
export const numero = (x: number, decimales: 0 | 1 | 2 = 0) => nf[decimales]!.format(x);
