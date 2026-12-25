import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import type { InformeTiempo, Jugador, Posiciones } from "../api/cliente.ts";
import { medirBloque, type Punto } from "./bloque.ts";
import { loPrincipal, nombrar, rachaMasLarga, soloIncluido } from "./informe.ts";
import { filtrar, ordenar, totales } from "./jugadores.ts";
import { cuadroEn, marcasEn, numerosQueEntran, vetaDe } from "./posiciones.ts";

interface Caso { caso: string; posiciones: Punto[]; esperado: Record<string, number> | null }
const casos: Caso[] = JSON.parse(readFileSync(new URL("../../../tests/bloque.json", import.meta.url), "utf8"));

for (const { caso, posiciones, esperado } of casos) {
  test(`bloque: ${caso}`, () => {
    const m = medirBloque(posiciones);
    if (!esperado) return assert.equal(m, null);
    const medido = { ...m, cx: m!.centro[0], cy: m!.centro[1] } as unknown as Record<string, number>;
    for (const [k, v] of Object.entries(esperado)) assert.ok(Math.abs(medido[k]! - v) < 1e-4, `${k}: ${medido[k]} ≠ ${v}`);
  });
}

// Dos cuadros: el track 1 va de x = 10 a x = 20; el 2 desaparece; el arquero (9) está en el arco.
const p: Posiciones = {
  medidas: {}, duracion: 0.2, arqueros: [9], grupos: [{ clase: "player", equipo: "home" }], tiempos: [0, 0.2], desde: [0, 3, 5],
  track: [1, 2, 9, 1, 9], grupo: [0, 0, 0, 0, 0], x: [1000, 3000, 100, 2000, 100], y: [500, 500, 3400, 500, 3400],
  en_video: { x: [100, 300, 10, 200, 10], pies: [50, 50, 90, 60, 90], alto: [20, 20, 30, 24, 30] },
};

test("el cuadro más cercano", () => {
  assert.deepEqual([-1, 0.1, 0.11, 9].map((t) => cuadroEn([0, 0.2], t)), [0, 0, 1, 1]);
});

test("entre dos cuadros, cada jugador se mueve en línea recta", () => {
  assert.deepEqual(marcasEn(p, 0.1).map((m) => [m.track, Math.round(m.x)]), [[1, 15], [2, 30], [9, 1]]);
  assert.deepEqual(marcasEn(p, 0.1)[0]!.enVideo, { x: 150, pies: 55, alto: 22 });   // y la marca del video, igual
  assert.equal(marcasEn({ ...p, en_video: null }, 0.1)[0]!.enVideo, null);
});

test("sobre el video se escriben solo los números que no pisan a otro", () => {
  const e = (track: number, x: number, y = 0) => ({ track, x, y, ancho: 20, alto: 10 });
  const entran = (...a: Parameters<typeof numerosQueEntran>) => [...numerosQueEntran(...a)].sort();
  assert.deepEqual(entran([e(1, 0), e(2, 100)], [], new Set()), [1, 2]);
  assert.deepEqual(entran([e(1, 0), e(2, 10, 5)], [], new Set()), [2]);          // gana el que está más cerca de la cámara…
  assert.deepEqual(entran([e(1, 0), e(2, 10, 5)], [], new Set([1])), [1]);       // …salvo que el otro ya estuviera: así no titilan
  assert.deepEqual(entran([e(1, 0)], [e(1, 0), e(7, 5)], new Set()), []);        // ni sobre otro jugador; sobre el propio, sí
});

test("la veta no cuenta al arquero y deja vacío lo que no puede medir", () => {
  const v = vetaDe(p, 1);
  assert.deepEqual([v.home, v.away], [[20], [null]]);
});

test("jugadores: filtros, orden y totales", () => {
  const j = (id: number, mas: Partial<Jugador>) => ({ id, numeros: [id], equipo: "home", zona: "defensa", tiempo: 40, distancia: 100, vel_max: 5, vel_prom: 1, ...mas }) as Jugador;
  const filas = [j(12, { numeros: [12, 345], vel_max: null }), j(7, { tiempo: 20, equipo: "away" }), j(30, { distancia: 300, vel_max: 8 }), j(4, { zona: "arquero", vel_max: 6 })];
  const todos = { duracion: 0, equipo: "todos", zona: "todas", buscar: "" } as const;
  const ids = (f: Jugador[]) => f.map((x) => x.id);
  assert.deepEqual(ids(filtrar(filas, { ...todos, duracion: 30 })), [12, 30, 4]);
  assert.deepEqual(ids(filtrar(filas, { ...todos, equipo: "away" })), [7]);
  assert.deepEqual(ids(filtrar(filas, { ...todos, buscar: " #34" })), [12]);   // busca en todos los números del grupo
  assert.deepEqual(ids(ordenar(filas, "vel_max", false)), [30, 4, 7, 12]);     // sin medir, al final
  assert.deepEqual(ids(ordenar(filas, "vel_max", true)), [7, 4, 30, 12]);
  assert.equal(ordenar(filas, "zona", true)[0]!.id, 4);
  assert.deepEqual(totales(filas), { distancia: 600, tiempoMedio: 35 });
  assert.deepEqual(totales([]), { distancia: 0, tiempoMedio: 0 });
});

// Un tiempo del informe. `centros`: metros desde la mitad de la cancha en cada minuto.
const informe = (centros: (number | null)[], mas: Partial<InformeTiempo> = {}): InformeTiempo => ({
  match_name: "uno", tiempo: 1, aviso: null, duracion: centros.length * 60, medidas: { largo: 100, ancho: 70 }, local_ataca: 1, detenido: { fuente: "estimado", tramos: [] }, bloque: [],
  minutos: centros.map((c) => (c === null ? { home: null, away: null } : { home: { centro: [45 + c, 35], caja: null }, away: { centro: [55 + c, 35], caja: null } })),
  mapa: [], estirado: [], tags: [], utiles: [], ...mas,
});

test("la racha más larga en un campo: la corta un minuto sin medir o en la mitad", () => {
  assert.deepEqual(rachaMasLarga([5, 5, null, 5, 5, 5, 1, -9, -9]), { desde: 3, hasta: 5, campo: "away" });
  assert.equal(rachaMasLarga([1, null, -1]), null);
});

test("el informe afirma solo lo que supera el error", () => {
  const n = nombrar({ away: " Los Álamos " });
  const frases = loPrincipal([informe([9, 9, 9, 9, 1, -9])], n);
  assert.deepEqual(frases, ["En el 1.er tiempo se jugó más en campo de Los Álamos: 4 de los 6 minutos que se pudieron medir.",
    "El tramo más largo de un solo lado fue en campo de Los Álamos: del minuto 1 al 4 del 1.er tiempo."]);
  assert.match(loPrincipal([informe([9, 9, -9, -9, 0])], n)[0]!, /repartido: 2 minutos en campo de Los Álamos y 2 en campo del local/);
  assert.match(loPrincipal([informe([9, -9, 0])], n)[0]!, /repartido: 1 minuto en campo de Los Álamos y 1 en campo del local/);
  assert.deepEqual(loPrincipal([informe([1, null])], n), []);
  const bloque = (a: number, b: number) => loPrincipal([informe([], { bloque: [{ equipo: "home", medido: 1, profundidad: a, amplitud: 40 }, { equipo: "away", medido: 1, profundidad: b, amplitud: 40 }] })], n);
  assert.match(bloque(33, 31)[0]!, /parecido/);
  assert.equal(bloque(40, 31)[0], "El bloque más largo fue el del local en el 1.er tiempo, 40 m; el más corto, el de Los Álamos en el 1.er tiempo, 31 m.");
});

test("lo destildado no va en la página que se comparte", () => {
  const util = (numero: number) => ({ patron: "desconectado", numero, equipo: "home" as const, inicios: [1], comentario: `el ${numero}`, jugada: p });
  const t = informe([], { utiles: [util(1), util(2)], tags: [{ tipo: "Salida", equipo: "home", t: 1 }] });
  assert.deepEqual(soloIncluido([t], ["uno util desconectado 1"])[0]!.utiles.map((u) => u.numero), [2]);
  const [sin] = soloIncluido([t], ["utiles", "tags"]);
  assert.deepEqual([sin!.utiles, sin!.tags], [[], []]);
});
