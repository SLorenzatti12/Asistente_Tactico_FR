import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import type { Posiciones } from "../api/cliente.ts";
import { medirBloque, type Punto } from "./bloque.ts";
import { cuadroEn, marcasEn, vetaDe } from "./posiciones.ts";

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
};

test("el cuadro más cercano", () => {
  assert.deepEqual([-1, 0.1, 0.11, 9].map((t) => cuadroEn([0, 0.2], t)), [0, 0, 1, 1]);
});

test("entre dos cuadros, cada jugador se mueve en línea recta", () => {
  assert.deepEqual(marcasEn(p, 0.1).map((m) => [m.track, Math.round(m.x)]), [[1, 15], [2, 30], [9, 1]]);
});

test("la veta no cuenta al arquero y deja vacío lo que no puede medir", () => {
  const v = vetaDe(p, 1);
  assert.deepEqual([v.home, v.away], [[20], [null]]);
});
