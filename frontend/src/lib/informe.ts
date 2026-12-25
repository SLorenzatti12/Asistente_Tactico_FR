import type { Equipo, InformeTiempo } from "../api/cliente";
import { EQUIPOS, mmss, numero, TIEMPOS } from "./formato.ts";

export interface Borrador { conclusiones: string; fuera: string[]; nombres?: Partial<Record<Equipo, string>> }

/** Cómo se nombra a cada equipo: por el nombre que se escribió o, si no hay, "el local" y "el visitante". */
export function nombrar(nombres: Borrador["nombres"]) {
  const propio = (e: Equipo) => nombres?.[e]?.trim();
  return {
    solo: (e: Equipo) => propio(e) || EQUIPOS[e],
    de: (e: Equipo) => (propio(e) ? `de ${propio(e)}` : `del ${EQUIPOS[e].toLowerCase()}`),
  };
}
export type Nombres = ReturnType<typeof nombrar>;

export const claveUtil = (t: InformeTiempo, u: InformeTiempo["utiles"][number]) => `${t.match_name} util ${u.patron} ${u.numero}`;
export const claveEstirado = (t: InformeTiempo, e: InformeTiempo["estirado"][number]) => `${t.match_name} estirado ${e.equipo}`;

/** Lo que se comparte: lo destildado no se esconde, se saca, porque un comentario puede nombrar a alguien. */
export function soloIncluido(tiempos: InformeTiempo[], fuera: string[]): InformeTiempo[] {
  const va = (seccion: string, clave: string) => !fuera.includes(seccion) && !fuera.includes(clave);
  return tiempos.map((t) => ({
    ...t,
    utiles: t.utiles.filter((u) => va("utiles", claveUtil(t, u))),
    estirado: t.estirado.filter((e) => va("estirado", claveEstirado(t, e))),
    tags: fuera.includes("tags") ? [] : t.tags,
  }));
}

/** Metros desde la mitad de la cancha hasta el medio de los dos bloques, en cada minuto.
    Positivo: en campo del visitante. null: no se vio lo suficiente a alguno de los dos. */
export const dondeSeJugo = (t: InformeTiempo): (number | null)[] =>
  t.minutos.map(({ home, away }) => (home && away ? (home.centro[0] + away.centro[0]) / 2 - Number(t.medidas.largo) / 2 : null));

const EN_LA_MITAD = 2;    // m: menos que esto entra en el error de la medición (decisiones.md, "Informe animado")
const lado = (v: number | null): Equipo | null => (v === null || Math.abs(v) <= EN_LA_MITAD ? null : v > 0 ? "away" : "home");

/** La seguidilla más larga de minutos en el mismo campo. */
export function rachaMasLarga(valores: (number | null)[]): { desde: number; hasta: number; campo: Equipo } | null {
  let mejor: { desde: number; hasta: number; campo: Equipo } | null = null, desde = 0;
  valores.forEach((v, i) => {
    const campo = lado(v);
    if (campo !== lado(valores[i - 1] ?? null)) desde = i;
    if (campo && (!mejor || i - desde > mejor.hasta - mejor.desde)) mejor = { desde, hasta: i, campo };
  });
  return mejor;
}

const MINUTOS_DE_RACHA = 3, MINUTOS_DE_VENTAJA = 3, DIFERENCIA_DE_TAGS = 5, LARGO_PARECIDO = 3;   // m

/** Lo que distingue a este partido, con reglas fijas: si la diferencia entra en el error, no se afirma. */
export function loPrincipal(tiempos: InformeTiempo[], n: Nombres): string[] {
  const frases: string[] = [];
  const del = (t: InformeTiempo) => (t.tiempo ? ` del ${TIEMPOS[t.tiempo]}` : "");
  for (const t of tiempos) {
    const v = dondeSeJugo(t), medidos = v.filter((x) => x !== null).length;
    if (medidos < MINUTOS_DE_RACHA) continue;
    const enVisitante = v.filter((x) => lado(x) === "away").length, enLocal = v.filter((x) => lado(x) === "home").length;
    const cuando = t.tiempo ? `En el ${TIEMPOS[t.tiempo]} se` : "Se", mas: Equipo = enVisitante > enLocal ? "away" : "home";
    frases.push(Math.abs(enVisitante - enLocal) >= Math.max(MINUTOS_DE_VENTAJA, medidos / 4)
      ? `${cuando} jugó más en campo ${n.de(mas)}: ${Math.max(enVisitante, enLocal)} de los ${medidos} minutos que se pudieron medir.`
      : `${cuando} jugó repartido: ${enVisitante} ${enVisitante === 1 ? "minuto" : "minutos"} en campo ${n.de("away")} y ${enLocal} en campo ${n.de("home")}, de ${medidos} que se pudieron medir.`);
  }
  const rachas = tiempos.flatMap((t) => { const r = rachaMasLarga(dondeSeJugo(t)); return r ? [{ t, ...r }] : []; });
  const racha = rachas.sort((a, b) => b.hasta - b.desde - (a.hasta - a.desde))[0];
  if (racha && racha.hasta - racha.desde + 1 >= MINUTOS_DE_RACHA)
    frases.push(`El tramo más largo de un solo lado fue en campo ${n.de(racha.campo)}: del minuto ${racha.desde + 1} al ${racha.hasta + 1}${del(racha.t)}.`);
  const paradas = tiempos.filter((t) => t.detenido.fuente === "tagueado").flatMap((t) => t.detenido.tramos.map(([a, b]) => ({ t, a, largo: b - a })));
  const parada = paradas.sort((a, b) => b.largo - a.largo)[0];
  if (parada) frases.push(`La parada más larga duró ${mmss(parada.largo)}, desde ${mmss(parada.a)}${del(parada.t)}.`);
  const porTipo = contarTags(tiempos).sort((a, b) => Math.abs(b.home - b.away) - Math.abs(a.home - a.away))[0];
  if (porTipo && Math.abs(porTipo.home - porTipo.away) >= DIFERENCIA_DE_TAGS)
    frases.push(`Lo que más separó a los equipos en lo tagueado: ${porTipo.tipo.toLowerCase()}, ${porTipo.home} ${n.de("home")} y ${porTipo.away} ${n.de("away")}.`);
  const largos = tiempos.flatMap((t) => t.bloque.flatMap((b) => (b.profundidad === null ? [] : [{ t, ...b, profundidad: b.profundidad }]))).sort((a, b) => a.profundidad - b.profundidad);
  const corto = largos[0], largo = largos.at(-1);
  if (corto && largo && corto !== largo)
    frases.push(largo.profundidad - corto.profundidad <= LARGO_PARECIDO
      ? `Los dos bloques midieron parecido de punta a punta: entre ${numero(corto.profundidad)} y ${numero(largo.profundidad)} m. No hay una diferencia que se pueda afirmar.`
      : `El bloque más largo fue el ${n.de(largo.equipo)}${del(largo.t).replace(" del", " en el")}, ${numero(largo.profundidad)} m; el más corto, el ${n.de(corto.equipo)}${del(corto.t).replace(" del", " en el")}, ${numero(corto.profundidad)} m.`);
  return frases;
}

export function contarTags(tiempos: InformeTiempo[]): { tipo: string; home: number; away: number }[] {
  const tags = tiempos.flatMap((t) => t.tags);
  return [...new Set(tags.map((g) => g.tipo))].sort((a, b) => a.localeCompare(b, "es")).map((tipo) => {
    const suyos = tags.filter((g) => g.tipo === tipo);
    return { tipo, home: suyos.filter((g) => g.equipo === "home").length, away: suyos.filter((g) => g.equipo === "away").length };
  });
}

/** Punto medio entre dos valores, o entre dos listas del mismo largo. */
export const entre = (a: number[], b: number[], k: number) => a.map((x, i) => x + (b[i]! - x) * k);
