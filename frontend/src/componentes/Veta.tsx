// La veta del partido: la única barra de tiempo. Dos capas, el local arriba y el
// visitante abajo; el espesor es la profundidad del bloque de cada equipo.
import { useMemo, useRef, useState, type PointerEvent } from "react";
import type { Equipo, Evento, Parada, Posiciones } from "../api/cliente";
import { EQUIPOS, mmss, numero } from "../lib/formato";
import { vetaDe } from "../lib/posiciones";
import type { Reloj } from "../lib/reloj";
import { entrada } from "./movimiento";
import { useCuadros, useTiempo } from "./useReloj";

const TRAMOS = 360;
const PASOS_EJE = [15, 30, 60, 300, 600, 900];

function capa(v: (number | null)[], signo: 1 | -1, tope: number): string {
  // Mediana de tres: saca el pico de un tramo suelto.
  const suave = v.map((x, i) => {
    const w = [v[i - 1], x, v[i + 1]].filter((y): y is number => y != null).sort((a, b) => a - b);
    return x === null || !w.length ? 0 : w[w.length >> 1]!;
  });
  return `M0 50 ${suave.map((x, i) => `L${i + 0.5} ${(50 - signo * (1.5 + 46 * Math.min(1, x / tope))).toFixed(1)}`).join(" ")} L${v.length} 50Z`;
}

export function Veta({ posiciones, reloj, eventos, paradas, onIr }: {
  posiciones: Posiciones; reloj: Reloj; eventos: Evento[]; paradas: Parada[]; onIr: (t: number) => void;
}) {
  const { duracion } = posiciones;
  const caja = useRef<HTMLDivElement>(null), barra = useRef<HTMLInputElement>(null);
  const [mira, setMira] = useState<number | null>(null);
  const { t } = useTiempo(reloj);
  const veta = useMemo(() => vetaDe(posiciones, TRAMOS), [posiciones]);
  const tope = Number(posiciones.medidas.largo) * 0.5;
  const capas = useMemo(() => [capa(veta.home, 1, tope), capa(veta.away, -1, tope)] as const, [veta, tope]);
  const pct = (s: number) => `${(100 * Math.min(s, duracion)) / duracion}%`;

  useCuadros(reloj, (ahora) => {
    caja.current?.style.setProperty("--p", pct(ahora));
    if (barra.current) barra.current.value = String(ahora);
  });

  const mirar = (e: PointerEvent<HTMLInputElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    setMira(Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * duracion);
  };
  const paso = PASOS_EJE.find((p) => duracion / p <= 12) ?? 900;
  const enMira = (e: Equipo) => veta[e][Math.min(TRAMOS - 1, Math.floor(((mira ?? 0) / duracion) * TRAMOS))];
  const parada = mira === null ? null : paradas.find((p) => mira >= p.inicio && mira <= (p.fin ?? p.inicio));

  const marcas = (equipo: Equipo) => (
    <div className={`veta-tags ${equipo}`} aria-hidden="true">
      {eventos.filter((e) => e.equipo === equipo).map((e) => (
        <button key={e.id} type="button" tabIndex={-1} style={{ left: pct(e.t) }} title={`${mmss(e.t)} ${e.tipo}, ${EQUIPOS[equipo]}`} onClick={() => onIr(e.inicio)} />
      ))}
    </div>
  );
  const dibujo = (clase: string) => (
    <svg className={clase} viewBox={`0 0 ${TRAMOS} 100`} preserveAspectRatio="none" aria-hidden="true">
      <path className="capa-local" d={capas[0]} /><path className="capa-visitante" d={capas[1]} />
    </svg>
  );

  return (
    <div className="veta" ref={caja}>
      {marcas("home")}
      <div className="veta-capas" ref={entrada}>
        {dibujo("por-venir")}{dibujo("jugado")}
        {paradas.map((p) => (
          <span key={p.id} className="veta-parada" style={{ left: pct(p.inicio), width: `calc(${pct((p.fin ?? t) - p.inicio)} + 1px)` }} />
        ))}
        <span className="veta-aguja" />
        <input ref={barra} type="range" min={0} max={duracion} step={0.1} defaultValue={0} aria-label="Momento del partido" aria-valuetext={mmss(t)}
               onInput={(e) => onIr(Number(e.currentTarget.value))} onPointerMove={mirar} onPointerLeave={() => setMira(null)} />
        {mira !== null && (
          <div className={`veta-lectura num ${mira > duracion / 2 ? "a-izquierda" : ""}`} style={{ left: pct(mira) }}>
            <strong>{mmss(mira)}</strong>{parada && " Juego detenido"}
            {(["home", "away"] as const).map((e) => <span key={e}>{EQUIPOS[e]} {enMira(e) == null ? "sin datos" : `${numero(enMira(e)!)} m`}</span>)}
            {(enMira("home") ?? enMira("away")) != null && " de profundidad"}
          </div>
        )}
      </div>
      {marcas("away")}
      <div className="veta-eje num" aria-hidden="true">
        {Array.from({ length: Math.floor(duracion / paso) + 1 }, (_, i) => i * paso).filter((s) => s < duracion * 0.97 || s === 0).map((s) => (
          <span key={s} style={{ left: pct(s) }}>{paso < 60 ? mmss(s) : `${s / 60}′`}</span>
        ))}
      </div>
    </div>
  );
}
