import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import type { Jugador, Posiciones } from "../api/cliente.ts";
import { medirBloque, type Punto } from "./bloque.ts";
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
