import type { Equipo, Jugador } from "../api/cliente";

export type Columna = "id" | "zona" | "tiempo" | "distancia" | "vel_prom" | "vel_max";

export function filtrar(filas: Jugador[], f: { duracion: number; equipo: Equipo | "todos"; zona: Jugador["zona"] | "todas"; buscar: string }): Jugador[] {
  const texto = f.buscar.replace(/\D/g, "");
  return filas.filter((j) => j.tiempo >= f.duracion && (f.equipo === "todos" || j.equipo === f.equipo) && (f.zona === "todas" || j.zona === f.zona)
    && (!texto || j.numeros.some((n) => String(n).includes(texto))));
}

const ORDEN_ZONA = ["arquero", "defensa", "mediocampo", "ataque"];

/** Lo que no se midió va siempre al final. */
export function ordenar(filas: Jugador[], por: Columna, asc: boolean): Jugador[] {
  const valor = (j: Jugador) => (por === "zona" ? ORDEN_ZONA.indexOf(j.zona) : j[por]);
  return [...filas].sort((a, b) => {
    const x = valor(a), y = valor(b);
    if (x === null || y === null) return Number(x === null) - Number(y === null);
    return asc ? x - y : y - x;
  });
}

export function totales(filas: Jugador[]): { distancia: number; tiempoMedio: number } {
  const suma = (de: (j: Jugador) => number) => filas.reduce((s, j) => s + de(j), 0);
  return { distancia: suma((j) => j.distancia), tiempoMedio: filas.length ? suma((j) => j.tiempo) / filas.length : 0 };
}
