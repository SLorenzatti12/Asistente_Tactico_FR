// El reloj de la escena de fondo, igual en la página, en el video de fondo y en el video completo.
export const lim = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
export const paso = (v, a, b) => { const t = lim((v - a) / (b - a)); return t * t * (3 - 2 * t); };
export const mezclar = (a, b, t) => a + (b - a) * t;

export const DESDE = 44, DURA = 12;   // el tramo del partido que se ve en el inicio: se juega cerca del medio y termina antes de una parada

/** Una torre no se prende de a poco: arranca, titila y queda. */
export const prende = (u) => (u < 0 ? 0 : u < .07 ? .55 : u < .16 ? .12 : u < .24 ? .7 : .7 + .3 * lim((u - .24) / .5));
export const apaga = (u) => (u < 0 ? 1 : u < .05 ? .5 : .5 * Math.exp(-(u - .05) * 9));

/** u: segundos desde que empieza el fondo. Se prende, se juega, se apaga y a oscuras quedan solo las marcas. */
export function fondo(u) {
  return {
    torresPrendidas: [0, 1, 2, 3].map((i) => .035 * paso(u, 0, .3) * (1 - paso(u, 11.4, 11.9)) + .965 * prende(u - .35 - [0, .28, .62, .8][i]) * apaga(u - 6 - [0, .45, .8, 1.3][i])),
    marcado: paso(u, 7.6, 8.1) * (1 - paso(u, 11, 11.6)),
  };
}
