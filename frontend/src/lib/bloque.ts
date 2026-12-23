// Métricas del bloque de un equipo. Las mismas cuentas que `medir_bloque` de
// backend/src/analysis/bloque.py: tests/bloque.json se prueba contra las dos.
export type Punto = readonly [number, number];

export interface Bloque {
  amplitud: number;
  profundidad: number;
  area: number;
  dispersion: number;
  centro: Punto;
  n: number;
  contorno: Punto[];
}

/** Envolvente convexa (Andrew); vacía si no hay 3 puntos no alineados. */
export function envolvente(p: Punto[]): Punto[] {
  const o = [...p].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const cruz = (q: Punto, a: Punto, b: Punto) => (a[0] - q[0]) * (b[1] - q[1]) - (a[1] - q[1]) * (b[0] - q[0]);
  const media = (puntos: Punto[]) => {
    const c: Punto[] = [];
    for (const q of puntos) {
      while (c.length >= 2 && cruz(c[c.length - 2]!, c[c.length - 1]!, q) <= 0) c.pop();
      c.push(q);
    }
    return c.slice(0, -1);
  };
  const h = [...media(o), ...media(o.reverse())];
  return h.length >= 3 ? h : [];
}

const rango = (v: number[]) => Math.max(...v) - Math.min(...v);

/** Solo la profundidad, que es lo que dibuja la veta (sin la envolvente). */
export function profundidad(p: Punto[]): number | null {
  return p.length < 2 ? null : rango(p.map((a) => a[0]));
}

export function medirBloque(q: Punto[]): Bloque | null {
  if (q.length < 2) return null;
  const x = q.map((a) => a[0]), y = q.map((a) => a[1]);
  const cx = x.reduce((a, b) => a + b, 0) / q.length, cy = y.reduce((a, b) => a + b, 0) / q.length;
  const contorno = envolvente(q);
  const area = Math.abs(contorno.reduce((s, a, i) => {
    const b = contorno[(i + 1) % contorno.length]!;
    return s + a[0] * b[1] - b[0] * a[1];
  }, 0)) / 2;
  return {
    amplitud: rango(y), profundidad: rango(x), area, centro: [cx, cy], n: q.length, contorno,
    dispersion: q.reduce((s, a) => s + Math.hypot(a[0] - cx, a[1] - cy), 0) / q.length,
  };
}
